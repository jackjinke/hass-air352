from __future__ import annotations

from pathlib import Path
import runpy
import unittest

from control_test_support import (
    FakeCoordinator,
    entity_by_unique_id,
    load_platform_module,
    setup_entities,
)
from fan_test_support import FanEntityFeature, load_fan_module, make_fan

CONST = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "custom_components" / "air352" / "const.py")
)


class DeviceDetectionTests(unittest.TestCase):
    def test_known_z120_and_z120d_keys_resolve_to_z120(self) -> None:
        for key in (CONST["Z120_PRODUCT_KEY"], CONST["Z120D_PRODUCT_KEY"]):
            with self.subTest(key=key):
                self.assertEqual(
                    CONST["resolve_product_key"]({"productKey": key}),
                    CONST["Z120_PRODUCT_KEY"],
                )

    def test_known_z90_and_z90d_keys_resolve_to_z90(self) -> None:
        for key in (CONST["Z90_PRODUCT_KEY"], CONST["Z90D_PRODUCT_KEY"]):
            with self.subTest(key=key):
                self.assertEqual(
                    CONST["resolve_product_key"]({"productKey": key}),
                    CONST["Z90_PRODUCT_KEY"],
                )

    def test_product_name_recovers_missing_or_unrecognized_keys(self) -> None:
        cases = [
            ({"productKey": None, "productName": "352@Z120@空气消毒机"}, CONST["Z120_PRODUCT_KEY"]),
            ({"productKey": "regional-z120", "productName": "352 Z120D"}, CONST["Z120_PRODUCT_KEY"]),
            ({"productKey": None, "productName": "352@Z90@空气消毒机"}, CONST["Z90_PRODUCT_KEY"]),
            ({"productKey": "regional-z90", "productName": "352 Z90D"}, CONST["Z90_PRODUCT_KEY"]),
        ]
        for device, expected in cases:
            with self.subTest(device=device):
                self.assertEqual(CONST["resolve_product_key"](device), expected)

    def test_non_air_category_is_not_overridden_by_name(self) -> None:
        device = {
            "productKey": "water-product",
            "productName": "352 Z120",
            "categoryKey": "WaterPurifier",
        }
        self.assertEqual(CONST["resolve_product_key"](device), "water-product")

    def test_similar_model_names_do_not_false_match(self) -> None:
        for name in ("352 Z1200 purifier", "352 Z900 purifier"):
            with self.subTest(name=name):
                self.assertIsNone(
                    CONST["resolve_product_key"]({"productKey": None, "productName": name})
                )


class Z120AndZ90PlatformControlTests(unittest.IsolatedAsyncioTestCase):
    async def test_z120d_gets_split_power_and_selects_and_disabled_fan(self) -> None:
        props = {"PowerSwitch": {"value": 1}, "WorkMode": {"value": 4}, "WindSpeed": {"value": 3}}
        coordinator = FakeCoordinator(
            props,
            product_key=CONST["Z120D_PRODUCT_KEY"],
            product_name="352@Z120@空气消毒机",
        )
        switch_mod = load_platform_module("switch")
        select_mod = load_platform_module("select")
        switches = await setup_entities(switch_mod, coordinator)
        selects = await setup_entities(select_mod, coordinator)
        self.assertTrue(entity_by_unique_id(switches, "iot-1_PowerSwitch").is_on)
        self.assertEqual(entity_by_unique_id(selects, "iot-1_WorkMode").current_option, "manual")
        self.assertEqual(entity_by_unique_id(selects, "iot-1_WindSpeed").current_option, "gear_3")

        fan_mod = load_fan_module()
        fan, _ = make_fan(
            fan_mod,
            props,
            product_key=CONST["Z120D_PRODUCT_KEY"],
            product_name="352@Z120@空气消毒机",
        )
        self.assertFalse(fan._attr_entity_registry_enabled_default)
        self.assertFalse(fan._attr_supported_features & FanEntityFeature.SET_SPEED)

    async def test_z90d_keeps_standard_fan_without_z120_split_controls(self) -> None:
        props = {"PowerSwitch": {"value": 1}, "WorkMode": {"value": 4}, "WindSpeed": {"value": 2}}
        coordinator = FakeCoordinator(
            props,
            product_key=CONST["Z90D_PRODUCT_KEY"],
            product_name="352@Z90@空气消毒机",
        )
        switch_mod = load_platform_module("switch")
        select_mod = load_platform_module("select")
        switches = await setup_entities(switch_mod, coordinator)
        selects = await setup_entities(select_mod, coordinator)
        self.assertEqual([e._attr_unique_id for e in switches], [])
        self.assertEqual(selects, [])

        fan_mod = load_fan_module()
        fan, _ = make_fan(
            fan_mod,
            props,
            product_key=CONST["Z90D_PRODUCT_KEY"],
            product_name="352@Z90@空气消毒机",
        )
        self.assertTrue(fan._attr_entity_registry_enabled_default)
        self.assertTrue(fan._attr_supported_features & FanEntityFeature.SET_SPEED)


class Z120OnlySentinelTests(unittest.IsolatedAsyncioTestCase):
    async def test_z120_sentinels_return_none_without_affecting_other_models(self) -> None:
        sensor_mod = load_platform_module("sensor")
        z120_coord = FakeCoordinator(
            {
                "AAL": {"value": 255},
                "CurrentTemperature": {"value": 327.6},
                "RelativeHumidity": {"value": 327.67},
                "airQualityGrade": {"value": 1},
            },
            product_key=CONST["Z120D_PRODUCT_KEY"],
        )
        z120_entities = await setup_entities(sensor_mod, z120_coord)
        for key in ("AAL", "CurrentTemperature", "RelativeHumidity", "airQualityGrade"):
            with self.subTest(key=key):
                self.assertIsNone(entity_by_unique_id(z120_entities, f"iot-1_{key}").native_value)

        other_coord = FakeCoordinator(
            {"AAL": {"value": 255}, "CurrentTemperature": {"value": 22.5}},
            product_key="another-product",
        )
        other_entities = await setup_entities(sensor_mod, other_coord)
        self.assertEqual(entity_by_unique_id(other_entities, "iot-1_AAL").native_value, 255)
        other_coord.data["iot-1"].pop("CurrentTemperature")
        self.assertIsNone(
            entity_by_unique_id(other_entities, "iot-1_CurrentTemperature").native_value
        )


if __name__ == "__main__":
    unittest.main()
