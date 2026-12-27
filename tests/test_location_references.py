import struct
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path


def write_fixture(path):
    text, blob = bytearray(), bytearray()

    def add(table, value):
        offset = len(table)
        table.extend(value.encode() + b"\0")
        return offset

    definitions = [
        ("ContractGenerator", 0, 2, 16, 1),
        ("LocationCondition_NotLocations", 2, 1, 8, 1),
        ("MissionPropertyValue_ScopedLocation", 3, 1, 8, 1),
        ("MissionProperty", 4, 3, 16, 2),
        ("MissionPropertyValue_CombinedDataSetEntries", 7, 1, 8, 1),
        ("MissionPropertyValue_Number", 8, 1, 1, 1),
    ]
    properties = [
        ("propertyOverrides", 3, 0x0010, 3),
        ("sharedProperties", 4, 0x0110, 0),
        ("locations", 3, 0x0210, 1),
        ("otherLocationFilter", 1, 0x0110, 0),
        ("missionVariableName", 0, 0x000A, 0),
        ("extendedTextToken", 0, 0x000A, 0),
        ("value", 0, 0x0110, 0),
        ("dataSetEntryProperties", 3, 0x0210, 1),
        ("amount", 0, 0x0006, 0),
    ]
    structs = b"".join(struct.pack("<IIHHI", add(blob, name), 0xFFFFFFFF, count, first, size)
                       for name, first, count, size, _ in definitions)
    props = b"".join(struct.pack("<I4H", add(blob, name), target, kind, conversion, 0)
                      for name, target, kind, conversion in properties)
    mappings = b"".join(struct.pack("<2I", count, i) for i, (*_, count) in enumerate(definitions))
    record = struct.pack("<4I16s2H", add(blob, "ContractGenerator.LocationReferences"),
                         add(text, "records/location_references.xml"), add(blob, "Test"), 0,
                         bytes(range(16)), 0, 16)
    weak = struct.pack("<8I", 3, 1, 3, 0, 0xFFFFFFFF, 0xFFFFFFFF, 3, 1)
    pickup, dropoff, token = (add(text, name) for name in ("Pickup", "Dropoff", "@Dropoff"))
    data = struct.pack("<18IB", 2, 0, 4, 0, 3, 0, 1, 0,
                       pickup, pickup, 2, 0, dropoff, token, 5, 0, 1, 3, 7)
    counts = [0] * 19
    counts[16] = 4
    header = struct.pack("<30I", 0, 8, 0, 0, len(definitions), len(properties), 0,
                         len(definitions), 1, *counts, len(text), len(blob))
    path.write_bytes(header + structs + props + mappings + record + weak + text + blob + data)


def check(record):
    assert record.tag == "ContractGenerator.LocationReferences", ET.tostring(record)
    pickup, dropoff = record.findall("propertyOverrides/MissionProperty")
    references = pickup.findall("value/MissionPropertyValue_ScopedLocation/otherLocationFilter/"
                                "LocationCondition_NotLocations/locations/MissionProperty")
    assert [ref.attrib for ref in references] == [
        {"missionVariableName": "Dropoff", "extendedTextToken": "@Dropoff", "value": "MissionProperty[0001]"},
        {"missionVariableName": "Pickup", "extendedTextToken": "Pickup", "value": "MissionProperty[0000]"},
    ], [ET.tostring(ref) for ref in references]
    assert all(len(ref) == 0 for ref in references)
    assert dropoff.find("value/MissionPropertyValue_Number").get("amount") == "7"
    shared = record.find("sharedProperties/MissionPropertyValue_CombinedDataSetEntries/dataSetEntryProperties/MissionProperty")
    assert shared.attrib == dropoff.attrib
    assert shared.find("value/MissionPropertyValue_Number").get("amount") == "7"


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        fixture = Path(directory) / "fixture.dcb"
        write_fixture(fixture)
        subprocess.run([Path(sys.argv[1]).resolve(), fixture], check=True)
        check(ET.parse(fixture.with_suffix(".xml")).getroot()[0])
        check(ET.parse(fixture.parent / "records/location_references.xml").getroot())
    print("Location exclusion references passed for aggregate and split XML.")
