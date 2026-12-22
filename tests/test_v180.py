"""v1.8.0: battery read while the motor runs keeps the at-rest value."""
from .test_deadbolt import LOCK, START, Fake, _detect, _setup, _tick

BATTERY = "sensor.hyeongwan_battery"


class SagFake(Fake):
    """Battery drops while the motor runs, like the real lock (68 -> 59)."""

    def __init__(self):
        super().__init__()
        self.battery = 68

    async def get_status(self, _id):
        data = await super().get_status(_id)
        return {**data, "battery": self.battery}


async def test_battery_sag_after_logged_open_is_ignored(hass, freezer):
    freezer.move_to(START)
    fake = SagFake()
    entry, p = await _setup(hass, fake)
    assert hass.states.get(BATTERY).state == "68"

    # someone opens at the door: the post-open check reads under load
    fake.battery = 59
    fake.opens()
    await _detect(hass, entry)
    await _tick(hass, freezer, 1)
    assert hass.states.get(LOCK).state == "unlocked"
    assert hass.states.get(BATTERY).state == "68"

    # door shuts and locks; battery recovers
    fake.door_closed = 1
    fake.deadbolt = 1
    fake.battery = 68
    await _tick(hass, freezer, 6)
    assert hass.states.get(LOCK).state == "locked"
    assert hass.states.get(BATTERY).state == "68"
    p.stop()


async def test_battery_sag_after_ha_unlock_is_ignored(hass, freezer):
    freezer.move_to(START)
    fake = SagFake()
    entry, p = await _setup(hass, fake)
    fake.battery = 60
    await hass.services.async_call(
        "lock", "unlock", {"entity_id": LOCK}, blocking=True
    )
    fake.deadbolt = 0
    await _tick(hass, freezer, 6)  # first check after HA_UNLOCK_SETTLE
    assert hass.states.get(BATTERY).state == "68"
    p.stop()


async def test_real_battery_drop_at_rest_is_shown(hass, freezer):
    freezer.move_to(START)
    fake = SagFake()
    entry, p = await _setup(hass, fake)
    fake.battery = 66  # slow real drain, no motor run
    await entry.runtime_data.status.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get(BATTERY).state == "66"

    # a lower reading long after the last open is real, not motor sag
    fake.battery = 59
    fake.opens()
    await _detect(hass, entry)
    await _tick(hass, freezer, 1)
    assert hass.states.get(BATTERY).state == "66"  # inside the window
    fake.door_closed = 1
    fake.deadbolt = 1
    await _tick(hass, freezer, 30)
    await entry.runtime_data.status.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get(BATTERY).state == "59"  # outside it: shown
    p.stop()
