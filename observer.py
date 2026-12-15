from datetime import datetime, timedelta
from enum import Enum
from typing import List, Optional
from pydantic import BaseModel

class ObservationStatus(str, Enum):
    CONFIRMED_STOOL = "排便確認（正常記録）"
    SUPPOSITORY_EFFECTIVE = "座薬効果あり（排便確認）"
    SUPPOSITORY_EXPELLED = "座薬流出疑い（投与5分未満の排出・要再確認）"
    SUPPOSITORY_UNCONFIRMED = "座薬後・排便未確認（経過観察中）"
    NULL_UNOBSERVED = "未観測（センサー未検知・判定保留）"

class ToiletSensorEvent(BaseModel):
    timestamp: datetime
    resident_id: str
    bristol_scale: Optional[int] = None  # 1〜7
    volume_level: Optional[str] = None   # "少" | "中" | "多"
    foreign_object_detected: bool = False  # 未溶解の座薬形状などを検知した場合
    flushed: bool = False

class ExcretionObserver:
    def __init__(self):
        self.suppository_logs: dict[str, datetime] = {}
        self.visit_history: dict[str, List[datetime]] = {}
        self.confirmed_records: List[dict] = []
        self.unobserved_records: List[dict] = []  # 未観測・判定保留も記録として残す

    def record_suppository(self, resident_id: str, administered_at: datetime):
        """座薬投与を記録し、30分間の『トイレ施錠不要・高感度観測ウィンドウ』を開始"""
        self.suppository_logs[resident_id] = administered_at

    def _is_frequent_visitor(self, resident_id: str, current_time: datetime) -> bool:
        """5〜7分おきの頻回入室（残便感・記憶曖昧ループ）を検知"""
        history = self.visit_history.get(resident_id, [])
        recent = [t for t in history if current_time - t <= timedelta(minutes=15)]
        return len(recent) >= 2

    def process_sensor_event(self, event: ToiletSensorEvent) -> dict:
        rid = event.resident_id
        self.visit_history.setdefault(rid, []).append(event.timestamp)

        sup_time = self.suppository_logs.get(rid)
        elapsed_since_sup = (event.timestamp - sup_time) if sup_time else None
        in_suppository_window = (
            elapsed_since_sup is not None
            and timedelta(0) <= elapsed_since_sup <= timedelta(minutes=30)
        )
        is_frequent = self._is_frequent_visitor(rid, event.timestamp)

        # パターンA：座薬投与から5分未満で未溶解排出・異物検知があった場合
        if (
            in_suppository_window
            and elapsed_since_sup < timedelta(minutes=5)
            and event.foreign_object_detected
        ):
            record = {
                "timestamp": event.timestamp.strftime("%H:%M"),
                "resident_id": rid,
                "status": ObservationStatus.SUPPOSITORY_EXPELLED.value,
                "high_alert_mode": True,
                "note": "座薬が効果発現前に流出した可能性あり。看護・介護スタッフへ通知",
            }
            self.confirmed_records.append(record)
            return record

        # パターンB：水洗直前のセンサー値で排便を確定ロック
        if event.bristol_scale is not None:
            status = (
                ObservationStatus.SUPPOSITORY_EFFECTIVE
                if in_suppository_window
                else ObservationStatus.CONFIRMED_STOOL
            )
            record = {
                "timestamp": event.timestamp.strftime("%H:%M"),
                "resident_id": rid,
                "status": status.value,
                "bristol_scale": event.bristol_scale,
                "volume": event.volume_level,
                "high_alert_mode": in_suppository_window or is_frequent,
                "note": "トイレを施錠せず本人の自律行動を維持したまま自動記録完了",
            }
            self.confirmed_records.append(record)
            return record

        # パターンC：排便未検知時は「便秘」と断定せず状態を切り分ける
        fallback_status = (
            ObservationStatus.SUPPOSITORY_UNCONFIRMED
            if in_suppository_window
            else ObservationStatus.NULL_UNOBSERVED
        )
        record = {
            "timestamp": event.timestamp.strftime("%H:%M"),
            "resident_id": rid,
            "status": fallback_status.value,
            "high_alert_mode": in_suppository_window or is_frequent,
            "note": "未観測（Null）として記録。記録空白による誤った下剤投与を防止",
        }
        self.unobserved_records.append(record)
        return record
