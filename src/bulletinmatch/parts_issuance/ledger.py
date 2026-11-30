from threading import RLock

from .contracts import PartLine, StockMovement


class StockError(ValueError):
    pass


class StockLedger:
    """线程安全的库存台账。

    库存的检查与扣减在同一把锁内完成，保证并发签发不会超扣；
    库存不足时整体不扣减（原子保留），因此失败重试不会产生半扣。
    """

    def __init__(self, stock_rows, parts_catalog=None):
        self._lock = RLock()
        self._on_hand = {}
        for row in stock_rows:
            code = row['code']
            quantity = row['on_hand']
            if type(quantity) is not int or quantity < 0:
                raise StockError(f'备件 {code} 库存必须为非负整数')
            if code in self._on_hand:
                raise StockError(f'备件 {code} 在台账中重复登记')
            self._on_hand[code] = quantity
        self._part_names = {}
        if parts_catalog is not None:
            for part in parts_catalog.get('parts', ()):
                self._part_names[part['code']] = part['name']
        self._movements = []

    @property
    def lock(self):
        return self._lock

    def name_of(self, code):
        return self._part_names.get(code, code)

    def snapshot(self):
        with self._lock:
            return dict(self._on_hand)

    def has(self, lines):
        """仅检查库存，不扣减；调用方必须在需要原子性时持有锁。"""
        for line in lines:
            if self._on_hand.get(line.code, 0) < line.quantity:
                return False
        return True

    def shortages(self, lines):
        missing = []
        for line in lines:
            available = self._on_hand.get(line.code, 0)
            if available < line.quantity:
                missing.append(PartLine(line.code, self.name_of(line.code), line.quantity - available))
        return tuple(missing)

    def reserve(self, dispatch_id, bulletin_id, lines):
        """在锁内原子检查并扣减；库存不足时不改动任何库存并返回缺件。"""
        with self._lock:
            missing = self.shortages(lines)
            if missing:
                return tuple(), missing
            movements = []
            for line in lines:
                self._on_hand[line.code] -= line.quantity
                movements.append(StockMovement(dispatch_id, bulletin_id, line.code,
                                               line.quantity, self._on_hand[line.code]))
            self._movements.extend(movements)
            return tuple(movements), tuple()

    def movements(self):
        with self._lock:
            return tuple(self._movements)

    def movement_receipt(self):
        with self._lock:
            return [movement.as_receipt() for movement in self._movements]

    def stock_receipt(self):
        with self._lock:
            return [{'code': code, 'name': self.name_of(code), 'on_hand': on_hand}
                    for code, on_hand in sorted(self._on_hand.items())]


class IdempotencyBook:
    """按工单记录已裁决结果，重复请求直接回放，不再次扣库存。"""

    def __init__(self):
        self._lock = RLock()
        self._decisions = {}

    def remember(self, dispatch_id, decision):
        with self._lock:
            self._decisions[dispatch_id] = decision

    def recall(self, dispatch_id):
        with self._lock:
            return self._decisions.get(dispatch_id)

    def keys(self):
        with self._lock:
            return frozenset(self._decisions)
