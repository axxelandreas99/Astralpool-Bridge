import unittest
from unittest.mock import patch
import bridge as b


def message(canal, cmd, raw):
    # En réception, la longueur compte les octets de données.
    data = bytes([b.dest_pour(canal), b.SRC_DEST.APP, cmd, 2, raw % 256, raw // 256])
    return data + bytes([sum(data) % 256])


class Disponibilite(unittest.TestCase):
    def setUp(self):
        for k in ("ph", "redox"):
            b.donnees[k].update(connecte=True, current=None, derniere_mesure=None)
            b.derniers_read[k] = None

    def test_expiration_et_reprise(self):
        for k, valeur in (("ph", 7.6), ("redox", 760)):
            with self.subTest(canal=k), patch.object(b.time, "monotonic") as clock:
                self.assertFalse(b.instantane_pompe(k)["disponible"])
                clock.return_value = 10
                lecture = message(k, b.CMD.READ, 760)
                b.traiter_message(lecture, k)
                self.assertEqual(b.instantane_pompe(k)["current"], valeur)
                clock.return_value += b.MAX_AGE_MESURE
                b.traiter_message(message(k, b.CMD.SETPOINT, 730), k)
                self.assertIsNone(b.instantane_pompe(k)["current"])
                b.traiter_message(lecture, k)
                self.assertEqual(b.instantane_pompe(k)["current"], valeur)

    def test_coupure(self):
        cfg = dict(ssid="test", pompe_ip="localhost", pompe_port=5050, local_iface="lo")
        b.traiter_message(message("redox", b.CMD.READ, 700), "redox")
        with patch.object(b.socket, "socket") as sock, patch.object(
                b.time, "sleep", side_effect=StopIteration):
            sock.return_value.recv.side_effect = [
                message("ph", b.CMD.SETPOINT, 730), message("ph", b.CMD.READ, 760), b""]
            with self.assertRaises(StopIteration):
                b.recevoir_pompe(cfg, "ph")
        self.assertFalse(b.instantane_pompe("ph")["connecte"])
        self.assertIsNone(b.donnees["ph"]["current"])
        self.assertEqual(b.donnees["ph"]["tPoint"], 7.3)
        self.assertEqual(b.instantane_pompe("redox")["current"], 700)
        b.donnees["ph"]["connecte"] = True
        self.assertFalse(b.instantane_pompe("ph")["disponible"])
