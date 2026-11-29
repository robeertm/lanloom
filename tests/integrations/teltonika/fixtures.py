"""Pages of a sample router as its REST API gives them. Every value is made up (the field names follow the manufacturer's
documentation, not a capture): the cell identities and tracking area are not from any real network, the operator is invented,
the identities are zeros."""
import copy

USER = "lanloom"
PASSWORD = "Sup3r-secret-pw-for-tests"
TOKEN = "tok-1234567890abcdef"
IMEI = "000000000000000"
IMSI = "001010000000000"
ICCID = "00000000000000000000"
NUMBER = "+000000000000"
SERIAL = "0000000000"

# 0x00ABCD12 = 11257106: base station 0xABCD = 43981, sector 0x12 = 18
ECI = 0x00ABCD12


def modems() -> dict:
    return {"success": True, "data": [
        {"id": "2-1", "name": "Internal modem", "state": "Connected", "conntype": "5G NSA", "operator": "example.net",
         "mcc": "001", "mnc": "01", "band": "LTE BAND 20", "cellid": "0x00ABCD12", "tac": "0x1234", "pci": 101, "earfcn": 6300,
         "rsrp": "-96 dBm", "rsrq": "-11 dB", "sinr": 9, "rssi": "-66 dBm", "cqi": 9, "bandwidth": "20 MHz",
         "ca": [{"band": "B3", "rsrp": -101, "rsrq": -13, "sinr": 7, "pci": 202, "bandwidth": "20 MHz"}, "B1"],
         "nr": {"band": "n78", "rsrp": -95, "rsrq": -10, "sinr": 14, "pci": 404, "bandwidth": "80 MHz"},
         "imei": IMEI, "imsi": IMSI, "iccid": ICCID, "number": NUMBER, "serial": SERIAL, "sim_state": "Inserted"},
        {"id": "3-1", "name": "Second modem", "state": "Searching", "conntype": "N/A", "operator": "N/A", "band": "N/A",
         "cellid": "N/A", "rsrp": "N/A", "rsrq": -9999, "sinr": "-", "rssi": "-", "imei": IMEI},
    ]}


def device() -> dict:
    return {"success": True, "data": {"mnfinfo": {"name": "RUTTEST0000", "serial": SERIAL, "mac": "00:00:00:00:00:00"},
                                      "static": {"device_name": "RUTTEST", "fw_version": "RUTTEST_R_00.01.02", "hostname": "router"},
                                      "board": {"model": "ignored"}}}


def modems_copy() -> dict:
    return copy.deepcopy(modems())


def device_copy() -> dict:
    return copy.deepcopy(device())
