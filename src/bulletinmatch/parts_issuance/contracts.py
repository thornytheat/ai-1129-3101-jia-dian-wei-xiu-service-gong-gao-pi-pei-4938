from dataclasses import dataclass
from typing import Literal

IssueStatus = Literal['issued', 'shortage', 'no_verified_bulletin']
AttemptOutcome = Literal['reserved', 'insufficient_stock', 'no_parts_catalog']


@dataclass(frozen=True, slots=True)
class PartLine:
    code: str
    name: str
    quantity: int

    def as_receipt(self):
        return {'code': self.code, 'name': self.name, 'quantity': self.quantity}


@dataclass(frozen=True, slots=True)
class BulletinKit:
    """通过型号、序列号、症状核验的公告对应的备件包。"""
    bulletin_id: str
    rank: int
    parts: tuple[PartLine, ...]

    def as_receipt(self):
        return {'bulletin_id': self.bulletin_id, 'rank': self.rank,
                'parts': [line.as_receipt() for line in self.parts]}


@dataclass(frozen=True, slots=True)
class OrderPlan:
    dispatch_id: str
    urgent: bool
    kits: tuple[BulletinKit, ...]
    skipped_bulletins: tuple[str, ...]
    rejected_bulletins: tuple[dict, ...]

    @property
    def has_verified_basis(self):
        return bool(self.kits)


@dataclass(frozen=True, slots=True)
class KitAttempt:
    bulletin_id: str
    rank: int
    outcome: AttemptOutcome
    shortages: tuple[PartLine, ...]
    note: str

    def as_receipt(self):
        return {'bulletin_id': self.bulletin_id, 'rank': self.rank, 'outcome': self.outcome,
                'shortages': [line.as_receipt() for line in self.shortages], 'note': self.note}


@dataclass(frozen=True, slots=True)
class DispatchDecision:
    dispatch_id: str
    urgent: bool
    status: IssueStatus
    bulletin_id: str | None
    rank: int | None
    issued_parts: tuple[PartLine, ...]
    attempts: tuple[KitAttempt, ...]
    reason: str | None
    replayed: bool

    def as_receipt(self):
        return {'dispatch_id': self.dispatch_id, 'urgent': self.urgent, 'status': self.status,
                'bulletin_id': self.bulletin_id, 'rank': self.rank,
                'issued_parts': [line.as_receipt() for line in self.issued_parts],
                'attempts': [row.as_receipt() for row in self.attempts],
                'reason': self.reason, 'replayed': self.replayed}


@dataclass(frozen=True, slots=True)
class StockMovement:
    dispatch_id: str
    bulletin_id: str
    code: str
    quantity: int
    on_hand_after: int

    def as_receipt(self):
        return {'dispatch_id': self.dispatch_id, 'bulletin_id': self.bulletin_id,
                'code': self.code, 'quantity': self.quantity, 'on_hand_after': self.on_hand_after}
