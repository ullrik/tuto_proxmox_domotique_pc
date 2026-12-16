#!/usr/bin/env python3

import json
import logging
import re
import subprocess
import time
from pathlib import Path

import paho.mqtt.client as mqtt

CONFIG_FILE = "/opt/proxmox-battery/config.json"

DEVICE_ID = "proxmox_elitebook_840_g4"
DEVICE_NAME = "HP EliteBook 840 G4 - Proxmox"

STATE_TOPIC = "proxmox/battery/state"
AVAILABILITY_TOPIC = "proxmox/battery/availability"
DISCOVERY_PREFIX = "homeassistant"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s"
)

with open(CONFIG_FILE, encoding="utf-8") as f:
    config = json.load(f)

INTERVAL = max(5, int(config.get("interval", 30)))

BATTERY_PATH = (
    "/org/freedesktop/UPower/devices/battery_BAT0"
)


def read_battery():
    """Récupère les données exposées par upower."""

    result = subprocess.run(
        ["upower", "-i", BATTERY_PATH],
        capture_output=True,
        text=True,
        check=True,
        timeout=10
    )

    raw = {}

    for line in result.stdout.splitlines():
        if ":" in line:
            key, value = line.strip().split(":", 1)
            raw[key.strip()] = value.strip()

    def number(key):
        value = raw.get(key)

        if not value:
            return None

        match = re.search(r"[-+]?\d+(?:\.\d+)?", value)

        return float(match.group()) if match else None

    def rounded(key, digits=2):
        value = number(key)
        return round(value, digits) if value is not None else None

    return {
        "time_to_full": rounded("time to full", 2),
        "time_to_empty": rounded("time to empty", 2),
        "percentage": rounded("percentage", 1),
        "status": raw.get("state"),
        "warning_level": raw.get("warning-level"),
        "health": rounded("capacity", 1),
        "energy": rounded("energy"),
        "energy_full": rounded("energy-full"),
        "energy_full_design": rounded("energy-full-design"),
        "power": rounded("energy-rate"),
        "voltage": rounded("voltage", 3),
        "cycles": number("charge-cycles")
    }


SENSORS = {
    "time_to_full": {
        "name": "Temps avant charge complète",
        "unit_of_measurement": "h",
        "state_class": "measurement"
    },
        "time_to_empty": {
        "name": "Autonomie restante",
        "unit_of_measurement": "h",
        "state_class": "measurement"
    },
    "percentage": {
        "name": "Charge",
        "unit_of_measurement": "%",
        "device_class": "battery",
        "state_class": "measurement"
    },
    "status": {
        "name": "État"
    },
    "warning_level": {
        "name": "Niveau d'alerte"
    },
    "health": {
        "name": "Santé",
        "unit_of_measurement": "%",
        "state_class": "measurement"
    },
    "energy": {
        "name": "Énergie restante",
        "unit_of_measurement": "Wh",
        "state_class": "measurement"
    },
    "energy_full": {
        "name": "Capacité maximale",
        "unit_of_measurement": "Wh",
        "state_class": "measurement"
    },
    "energy_full_design": {
        "name": "Capacité nominale",
        "unit_of_measurement": "Wh",
        "state_class": "measurement"
    },
    "power": {
        "name": "Puissance batterie",
        "unit_of_measurement": "W",
        "device_class": "power",
        "state_class": "measurement"
    },
    "voltage": {
        "name": "Tension",
        "unit_of_measurement": "V",
        "device_class": "voltage",
        "state_class": "measurement"
    },
    "cycles": {
        "name": "Cycles de charge",
        "state_class": "total_increasing"
    }
}


def publish_discovery(client):
    """Déclare automatiquement les capteurs dans Home Assistant."""

    device = {
        "identifiers": [DEVICE_ID],
        "name": DEVICE_NAME,
        "manufacturer": "HP",
        "model": "EliteBook 840 G4"
    }

    for key, settings in SENSORS.items():

        topic = (
            f"{DISCOVERY_PREFIX}/sensor/"
            f"{DEVICE_ID}/{key}/config"
        )

        payload = {
            "name": settings["name"],
            "unique_id": f"{DEVICE_ID}_{key}",
            "state_topic": STATE_TOPIC,
            "value_template": "{{ value_json." + key + " }}",
            "availability_topic": AVAILABILITY_TOPIC,
            "payload_available": "online",
            "payload_not_available": "offline",
            "device": device
        }

        payload.update({
            k: v for k, v in settings.items()
            if k != "name"
        })

        client.publish(
            topic,
            json.dumps(payload, ensure_ascii=False),
            qos=1,
            retain=True
        )


def main():

    if hasattr(mqtt, "CallbackAPIVersion"):
        client = mqtt.Client(
            mqtt.CallbackAPIVersion.VERSION2,
            client_id=DEVICE_ID
        )
    else:
        client = mqtt.Client(client_id=DEVICE_ID)

    client.username_pw_set(
        config["mqtt_user"],
        config["mqtt_password"]
    )

    client.will_set(
        AVAILABILITY_TOPIC,
        payload="offline",
        qos=1,
        retain=True
    )

    client.connect(
        config["mqtt_host"],
        int(config["mqtt_port"]),
        keepalive=60
    )

    client.loop_start()

    try:
        while not client.is_connected():
            time.sleep(0.2)

        publish_discovery(client)

        client.publish(
            AVAILABILITY_TOPIC,
            "online",
            qos=1,
            retain=True
        )

        while True:
            try:
                data = read_battery()

                if data["percentage"] is None:
                    raise ValueError(
                        "Niveau de batterie indisponible"
                    )

                if client.is_connected():

                    client.publish(
                        STATE_TOPIC,
                        json.dumps(data),
                        qos=1,
                        retain=True
                    )

                    client.publish(
                        AVAILABILITY_TOPIC,
                        "online",
                        qos=1,
                        retain=True
                    )

                    logging.info(
                        "Batterie : %s%% | %s",
                        data["percentage"],
                        data["status"]
                    )

                else:
                    logging.warning("MQTT déconnecté")

            except Exception:
                logging.exception(
                    "Erreur de lecture ou publication"
                )

            time.sleep(INTERVAL)

    finally:
        if client.is_connected():
            client.publish(
                AVAILABILITY_TOPIC,
                "offline",
                qos=1,
                retain=True
            ).wait_for_publish(timeout=5)

        client.disconnect()
        client.loop_stop()


if __name__ == "__main__":
    main()
