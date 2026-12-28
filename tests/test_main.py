"""Tests for shellies_discovery_gen2.py."""

import json
import re
import sys
import types
from importlib import util
from pathlib import Path
from unittest.mock import Mock

import pytest
from syrupy import SnapshotAssertion

SCRIPT_PATH = (
    Path(__file__).resolve().parents[1]
    / "python_scripts"
    / "shellies_discovery_gen2.py"
)
FIXTURES_PATH = Path(__file__).resolve().parent / "fixtures"
MODULE_NAME = "python_scripts.shellies_discovery_gen2"


def run_script(*, data, logger, hass=None):
    """Load and execute the script as a module for coverage."""
    if MODULE_NAME in sys.modules:
        del sys.modules[MODULE_NAME]

    if "python_scripts" not in sys.modules:
        package = types.ModuleType("python_scripts")
        package.__path__ = [str(SCRIPT_PATH.parent)]
        sys.modules["python_scripts"] = package

    spec = util.spec_from_file_location(MODULE_NAME, SCRIPT_PATH)
    if spec is None or spec.loader is None:
        raise RuntimeError("Unable to load module spec for shellies_discovery_gen2")

    module = util.module_from_spec(spec)
    module.data = data
    module.logger = logger
    if hass is not None:
        module.hass = hass
    sys.modules[MODULE_NAME] = module
    spec.loader.exec_module(module)
    return module


def test_none_device_id() -> None:
    """Test that the script raises a ValueError when the device id is None."""
    logger = Mock()
    data = {"id": None}

    with pytest.raises(
        ValueError,
        match=re.escape("id value None is not valid, check script configuration"),
    ):
        run_script(logger=logger, data=data)


def test_unsupported_model() -> None:
    """Test that the script raises a ValueError for unsupported models."""
    logger = Mock()
    data = {"id": "unsupported-1234"}

    with pytest.raises(
        ValueError,
        match=re.escape(
            "model unsupported is not supported, please open a feature request"
        ),
    ):
        run_script(logger=logger, data=data)


def test_script_prefix_with_trailing_slash() -> None:
    """Test that the script rejects a script prefix ending with '/'."""
    logger = Mock()
    data = {
        "id": "shellyplus1-123456",
        "device_config": {},
        "script_prefix": "bad/prefix/",
    }

    with pytest.raises(
        ValueError,
        match=re.escape(
            "Script prefix value bad/prefix/ is not valid, check script configuration"
        ),
    ):
        run_script(logger=logger, data=data)


def test_invalid_qos() -> None:
    """Test that the script rejects invalid QoS values."""
    logger = Mock()
    data = {
        "id": "shellyplus1-123456",
        "device_config": {},
        "qos": 3,
    }

    with pytest.raises(
        ValueError,
        match=re.escape("QoS value 3 is not valid, check script configuration"),
    ):
        run_script(logger=logger, data=data)


def test_missing_mqtt_component() -> None:
    """Test that the script rejects device configs without MQTT component."""
    logger = Mock()
    data = {
        "id": "shellyplus1-123456",
        "device_config": {
            "components": [
                {"key": "bluetooth", "config": {}, "attrs": {}},
            ],
        },
    }

    with pytest.raises(
        ValueError,
        match=re.escape(
            "Missing MQTT component, probably 'Shelly.GetComponent' pagination problem"
        ),
    ):
        run_script(logger=logger, data=data)


def test_mqtt_prefix_with_space() -> None:
    """Test that the script rejects MQTT prefix values containing spaces."""
    logger = Mock()
    data = {
        "id": "shellyplus1-123456",
        "device_config": {
            "components": [
                {
                    "key": "mqtt",
                    "config": {"topic_prefix": "bad topic"},
                    "attrs": {},
                },
            ],
        },
    }

    with pytest.raises(
        ValueError,
        match=re.escape(
            "MQTT prefix value bad topic/ is not valid, check device configuration"
        ),
    ):
        run_script(logger=logger, data=data)


@pytest.mark.parametrize(
    "device_fixture",
    [
        "shelly_1_gen4",
        "shelly_dimmer_gen4",
        "shelly_plug_m_gen3",
        "shelly_plug_pm_gen3",
        "shelly_blu_rc_button_4_zb",
        "shelly_blu_ht_zb",
        "shelly_blu_ht_display_zb",
        "shelly_flood_s_gen4",
        "shelly_multicolor_bulb_gen3",
        "shelly_plus_1pm",
        "shelly_plus_1pm_scripts",
        "shelly_pro_3em",
        "shelly_pro_3em_3ct63_monophase",
        "shelly_power_strip_gen4",
        "shelly_wall_display_x1i",
        "shelly_duo_bulb_gen3",
        "topac_eve01_11r",
        "virtual_components",
        "linkedgo_st1820",
        "linkedgo_st1820_components",
        "shelly_plus_rgbw_pm",
        "shelly_pro_4pm_inputs_switch",
        "frankever_irrigation_controller_fk_06x",
        "frankever_irrigation_controller_fk_06x_components",
        "shelly_pill",
        "shelly_pill_components",
    ],
)
def test_device(snapshot: SnapshotAssertion, device_fixture: str) -> None:
    """Test for Shelly devices."""
    logger = Mock()
    hass = Mock()
    hass.services = Mock()
    fixture_path = FIXTURES_PATH / f"{device_fixture}.json"
    data = json.loads(fixture_path.read_text())

    result = run_script(logger=logger, data=data, hass=hass)

    assert result.config_data
    assert hass.services.call.called

    for call in range(len(hass.services.call.call_args_list)):
        topic = hass.services.call.call_args_list[call][0][2]["topic"]
        payload = hass.services.call.call_args_list[call][0][2].get("payload")
        if not payload:
            continue
        assert topic == snapshot(name=f"{call}-topic")
        assert json.loads(payload) == snapshot(name=f"{call}-payload")


@pytest.mark.parametrize("platform", ["light", "fan"])
def test_relay_child_device(platform: str) -> None:
    """Test child device discovery for a relay configured as a light or fan."""
    data = json.loads((FIXTURES_PATH / "shelly_pro_4pm_inputs_switch.json").read_text())
    data["device_config"]["sys"]["ui_data"] = {"consumption_types": [platform]}
    hass = Mock()

    run_script(logger=Mock(), data=data, hass=hass)

    payloads = {
        call.args[2]["topic"]: json.loads(call.args[2]["payload"])
        for call in hass.services.call.call_args_list
        if call.args[2].get("payload")
    }
    device_id = data["id"]
    parent = payloads[f"homeassistant/button/{device_id}-restart/config"]["dev"]
    relay = payloads[f"homeassistant/{platform}/{device_id}-0/config"]
    assert relay["uniq_id"] == f"{device_id}-0"
    assert relay["dev"] == {
        **parent,
        "cdev": {"ids": ["aa:bb:cc:dd:ee:ff-0"], "name": "Relay 0"},
    }


@pytest.mark.parametrize(
    ("sys_device_name", "expected_device_name"),
    [
        ("Garden Irrigation", "Garden Irrigation"),
        ("Dan's Plug", "Dan_s Plug"),
        ("", "Shelly Plug US Gen4 AABBCCDDEEFF"),
        (None, "Shelly Plug US Gen4 AABBCCDDEEFF"),
    ],
)
def test_components_response_device_name(
    sys_device_name: str | None, expected_device_name: str
) -> None:
    """Test the device name in payloads generated from a GetComponents response."""
    logger = Mock()
    hass = Mock()
    hass.services = Mock()
    fixture_path = FIXTURES_PATH / "virtual_components.json"
    data = json.loads(fixture_path.read_text())

    for page in data["device_config"]["components"]:
        for component in page["components"]:
            if component["key"] == "sys":
                component["config"]["device"]["name"] = sys_device_name

    run_script(logger=logger, data=data, hass=hass)

    payloads = [
        json.loads(call[0][2]["payload"])
        for call in hass.services.call.call_args_list
        if call[0][2].get("payload")
    ]

    assert payloads
    assert all(payload["dev"]["name"] == expected_device_name for payload in payloads)


def test_components_response_device_name_with_bthome_device() -> None:
    """Test the gateway device name fallback when a BTHome device is paired."""
    logger = Mock()
    hass = Mock()
    hass.services = Mock()
    fixture_path = FIXTURES_PATH / "virtual_components.json"
    data = json.loads(fixture_path.read_text())
    gateway_mac = "aa:bb:cc:dd:ee:ff"

    for page in data["device_config"]["components"]:
        for component in page["components"]:
            if component["key"] == "sys":
                component["config"]["device"]["name"] = None
    data["device_config"]["components"][0]["components"].append(
        {
            "key": "bthomedevice:200",
            "status": {"id": 200, "rssi": -58, "battery": 100},
            "config": {
                "id": 200,
                "addr": "11:22:33:44:55:66",
                "name": "FourButtonSwitch",
                "key": None,
                "meta": {"ui": {"view": "regular", "icon": None}},
            },
            "attrs": {"flags": 0, "model_id": 22},
        }
    )

    run_script(logger=logger, data=data, hass=hass)

    gateway_payloads = [
        payload
        for call in hass.services.call.call_args_list
        if call[0][2].get("payload")
        and (payload := json.loads(call[0][2]["payload"]))["dev"]["ids"]
        == [gateway_mac]
    ]

    assert gateway_payloads
    assert all(
        payload["dev"]["name"] == "Shelly Plug US Gen4 AABBCCDDEEFF"
        for payload in gateway_payloads
    )


def test_pill_sensors_with_bthome_devices() -> None:
    """Test that paired BTHome devices don't change the Pill sensor identifiers."""
    data = json.loads((FIXTURES_PATH / "shelly_pill_components.json").read_text())
    components = data["device_config"]["components"]
    probe = next(comp for comp in components if comp["key"] == "temperature:201")
    probe["config"]["name"] = "Dan's probe"
    components.extend(
        [
            {
                "key": "bthomedevice:200",
                "config": {
                    "id": 200,
                    "addr": "11:22:33:44:55:66",
                    "name": None,
                    "meta": {"ui": {}},
                },
                "attrs": {"model_id": 22},
            },
            {
                "key": "bthomedevice:201",
                "config": {
                    "id": 201,
                    "addr": "22:33:44:55:66:77",
                    "name": None,
                    "meta": {"ui": {"local_name": "unsupported"}},
                },
                "attrs": {},
            },
        ]
    )
    hass = Mock()

    run_script(logger=Mock(), data=data, hass=hass)

    payloads = {
        call.args[2]["topic"]: json.loads(call.args[2]["payload"])
        for call in hass.services.call.call_args_list
        if call.args[2].get("payload")
    }
    device_id = data["id"]
    for sensor_id, name in ((200, "Temperature 200"), (201, "Dan_s probe")):
        unique_id = f"{device_id}-{sensor_id}-temperature"
        sensor = payloads[f"homeassistant/sensor/{unique_id}/config"]
        assert sensor["uniq_id"] == unique_id
        assert sensor["name"] == name
