from datetime import datetime, timedelta
from observer import ExcretionObserver, ObservationStatus, ToiletSensorEvent

def test_suppository_effective_without_locking_door():
    obs = ExcretionObserver()
    base = datetime(2026, 12, 15, 10, 0)
    obs.record_suppository("user_01", base)

    # 18分後に本人が1人で入室し、排便後にそのまま水洗したケース
    res = obs.process_sensor_event(
        ToiletSensorEvent(
            timestamp=base + timedelta(minutes=18),
            resident_id="user_01",
            bristol_scale=4,
            volume_level="中",
            flushed=True,
        )
    )
    assert res["status"] == ObservationStatus.SUPPOSITORY_EFFECTIVE.value
    assert res["high_alert_mode"] is True

def test_suppository_expelled_early():
    obs = ExcretionObserver()
    base = datetime(2026, 12, 15, 10, 0)
    obs.record_suppository("user_01", base)

    # 3分後に座薬が溶けずに排出されたケース
    res = obs.process_sensor_event(
        ToiletSensorEvent(
            timestamp=base + timedelta(minutes=3),
            resident_id="user_01",
            foreign_object_detected=True,
            flushed=True,
        )
    )
    assert res["status"] == ObservationStatus.SUPPOSITORY_EXPELLED.value

def test_frequent_visits_catch_stool_on_third_try():
    obs = ExcretionObserver()
    base = datetime(2026, 12, 15, 14, 0)

    # 5分おきに3回入室し、3回目で排便して流したケース
    obs.process_sensor_event(ToiletSensorEvent(timestamp=base, resident_id="user_02"))
    obs.process_sensor_event(ToiletSensorEvent(timestamp=base + timedelta(minutes=5), resident_id="user_02"))
    res = obs.process_sensor_event(
        ToiletSensorEvent(
            timestamp=base + timedelta(minutes=10),
            resident_id="user_02",
            bristol_scale=3,
            volume_level="少",
            flushed=True,
        )
    )
    assert res["status"] == ObservationStatus.CONFIRMED_STOOL.value
    assert res["high_alert_mode"] is True


def test_unobserved_event_is_kept_in_records():
    obs = ExcretionObserver()
    ev = ToiletSensorEvent(timestamp=datetime(2026, 12, 15, 10, 0), resident_id="A")
    rec = obs.process_sensor_event(ev)
    assert rec["status"] == ObservationStatus.NULL_UNOBSERVED.value
    assert obs.unobserved_records == [rec]
    assert obs.confirmed_records == []


def test_unobserved_event_after_suppository_stays_out_of_confirmed_records():
    obs = ExcretionObserver()
    base = datetime(2026, 12, 15, 10, 0)
    obs.record_suppository("A", base)

    rec = obs.process_sensor_event(
        ToiletSensorEvent(
            timestamp=base + timedelta(minutes=18),
            resident_id="A",
            flushed=True,
        )
    )

    assert rec["status"] == "座薬後・排便未確認（経過観察中）"
    assert rec["high_alert_mode"] is True
    assert obs.unobserved_records == [rec]
    assert obs.confirmed_records == []
