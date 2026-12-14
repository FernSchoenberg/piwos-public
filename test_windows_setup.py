import tempfile
import unittest
from pathlib import Path
from windows_setup import lookup_airport, make_config

class SetupTests(unittest.TestCase):
    def test_lookup(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"airport.csv"
            p.write_text("ident,gps_code,local_code,name,latitude,longitude,elevation_m,timezone\nKJFK,KJFK,JFK,Test,40.64,-73.78,4,America/New_York\n",encoding="utf-8")
            self.assertEqual(lookup_airport("kjfk",p)["timezone"],"America/New_York")
            with self.assertRaises(ValueError):
                lookup_airport("",p)
            with self.assertRaises(ValueError):
                lookup_airport("ZZZZ",p)
    def test_required_and_defaults(self):
        data=dict(icao="KJFK",name="",latitude="40.64",longitude="-73.78",timezone="UTC",
                  elevation_m="",awos_url="",observation_max_age_minutes="75",
                  nearby_max_distance_nm="50",aircraft_file="",overlay_file="",airport_layout_file="",regional="auto")
        self.assertEqual(make_config(data)["icao"],"KJFK")
        self.assertNotIn("us_regional_feeds",make_config(data))
        for key in ("precipitation_radar", "automatic_map_switching"):
            self.assertIs(make_config(data)[key], True)
            self.assertIs(make_config(dict(data, **{key: False}))[key], False)
            with self.assertRaises(ValueError):
                make_config(dict(data, **{key: "false"}))
        for key,value in (("icao",""),("latitude",""),("longitude","181"),("timezone","Not/AZone")):
            with self.subTest(key=key), self.assertRaises(ValueError):
                make_config(dict(data,**{key:value}))

if __name__=="__main__":
    unittest.main()
