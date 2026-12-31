"""Google 속성 변환에서 '없음(0)'과 '정보 없음(-1)'이 섞이지 않는지 확인합니다."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from mapping_utils import map_google_to_yelp_style  # noqa: E402


class MappingTest(unittest.TestCase):
    def test_missing_info_is_unknown_not_absent(self):
        attrs = map_google_to_yelp_style({})
        for key in ("BusinessParking", "RestaurantsGoodForGroups", "GoodForKids", "DineIn", "Vegetarian"):
            self.assertEqual(attrs[key], -1, key)

    def test_explicit_false_is_absent(self):
        attrs = map_google_to_yelp_style({
            "parkingOptions": {"freeParkingLot": False},
            "goodForGroups": False,
        })
        self.assertEqual(attrs["BusinessParking"], 0)
        self.assertEqual(attrs["RestaurantsGoodForGroups"], 0)

    def test_true_is_present(self):
        attrs = map_google_to_yelp_style({
            "parkingOptions": {"paidParkingLot": True},
            "menuForChildren": True,
        })
        self.assertEqual(attrs["BusinessParking"], 1)
        self.assertEqual(attrs["GoodForKids"], 1)


if __name__ == "__main__":
    unittest.main()
