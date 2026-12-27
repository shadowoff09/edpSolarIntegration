import asyncio
import base64
import functools
import hashlib
import hmac
import json
import logging
import os
import secrets
import string
import threading
import time
import uuid

import boto3
from AWSIoTPythonSDK.MQTTLib import AWSIoTMQTTClient
from homeassistant.helpers.dispatcher import async_dispatcher_send
from warrant.aws_srp import (
    AWSSRP,
    get_random,
    hash_sha256,
    hex_hash,
    hex_to_long,
    pad_hex,
)

from .const import (
    CLIENT_ID,
    CLIENT_SECRET,
    ID_USER_POOL,
    IDENTITY_POOL_ID,
    IOT_HOST,
    REGION,
    USER_POOL_ID,
)
from .devices_enum import DeviceConfig
from .trapezoidal_riemann_sum import TrapezoidalRiemannSum

_LOGGER = logging.getLogger(__name__)

DEFAULT_STALE_TIMEOUT = 45.0  # seconds without telemetry before setting power to 0


class EdpSolarApi:
    def __init__(self, username, password, hass=None, stale_timeout=DEFAULT_STALE_TIMEOUT, session=None):
        self.username = username
        self.password = password
        self.hass = hass
        self.session = session
        self.stale_timeout = float(stale_timeout)
        self._lock = threading.Lock()
        self._mqtt_client = None

        # State variables for sensors
        self.instant_power_produced = 0
        self.instant_power_consumed = None
        self.instant_power_from_grid = 0
        self.instant_power_injected = 0
        self.available_device_ids = []
        self.available_devices = {}
        self.house_id = None
        self.user_id = None

        # Device connectivity and telemetry tracking
        self.production_status = "offline"
        self.grid_status = "offline"
        self.production_last_seen = None
        self.grid_last_seen = None

        self.energy_consumed = TrapezoidalRiemannSum()
        self.energy_produced = TrapezoidalRiemannSum()
        self.energy_from_grid = TrapezoidalRiemannSum()
        self.energy_injected = TrapezoidalRiemannSum()

        self._stop_event = threading.Event()
        self._mqtt_thread = None

        self.mqttRefresh = 0
        self.mqttRefreshPeriod = 600
        self.mqqtRefreshPeriod = 600  # Backwards compatibility

        # Authentication variables
        self.access_token = None
        self.id_token = None
        self.refresh_token = None
        self.device_key = None
        self.device_group_key = None
        self.identity_id = None
        self.access_key = None
        self.secret_key = None
        self.session_token = None
        self.expiration = None
        self.experiation = None  # Backwards compatibility typo
        self._credentials_expire_at = None

        self._background_tasks = []

    def start(self):
        """Start the authentication and MQTT subscription process in a background thread."""
        self._mqtt_thread = threading.Thread(target=self._run, daemon=True)
        self._mqtt_thread.start()

    def stop(self):
        """Stop the MQTT client and background tasks."""
        self._stop_event.set()
        for task in self._background_tasks:
            if not task.done():
                task.cancel()
        if self._mqtt_client:
            try:
                self._mqtt_client.disconnect()
            except Exception as e:
                _LOGGER.debug("Error disconnecting MQTT client on stop: %s", e)
        if self._mqtt_thread:
            self._mqtt_thread.join(timeout=5)

    def _run(self):
        try:
            self.hass.loop.call_soon_threadsafe(
                lambda: self.hass.async_create_task(self._authenticate_and_subscribe())
            )
        except Exception as ex:
            _LOGGER.error("EDP Solar API thread crashed: %s", ex, exc_info=True)

    async def async_send_signal(self):
        """Dispatch signal to update Home Assistant sensors."""
        try:
            async_dispatcher_send(self.hass, "edp_solar_update")
        except Exception as e:
            _LOGGER.error("Signal dispatch failed: %s", e)

    def _dispatch_signal_safely(self):
        """Helper to fire the dispatcher signal safely from any thread or coroutine."""
        if not self.hass:
            return
        try:
            self.hass.loop.call_soon_threadsafe(
                async_dispatcher_send, self.hass, "edp_solar_update"
            )
        except Exception as e:
            _LOGGER.error("Safe signal dispatch failed: %s", e)

    # --- Helper functions ---
    @staticmethod
    def get_secret_hash(username, client_id, client_secret):
        message = username + client_id
        dig = hmac.new(
            client_secret.encode("utf-8"),
            msg=message.encode("utf-8"),
            digestmod=hashlib.sha256,
        ).digest()
        return base64.b64encode(dig).decode()

    @staticmethod
    def generate_random_device_password(length=16):
        letters = string.ascii_letters
        digits = string.digits
        symbols = "!@#$%^&*()_+-=[]{}|;:,.<>?"
        all_chars = letters + digits + symbols
        password = [
            secrets.choice(letters),
            secrets.choice(digits),
            secrets.choice(symbols),
        ] + [secrets.choice(all_chars) for _ in range(length - 3)]
        secrets.SystemRandom().shuffle(password)
        return "".join(password)

    @staticmethod
    def generate_device_secret_verifier(
        username, device_key, device_group_key, device_password, pool_id, client_id, client
    ):
        device_and_pw = f"{device_group_key}{device_key}:{device_password}"
        device_and_pw_hash = hash_sha256(device_and_pw.encode("utf-8"))
        salt = pad_hex(get_random(16))
        x_value = hex_to_long(hex_hash(salt + device_and_pw_hash))
        srp_helper = AWSSRP(
            username=username,
            password=device_password,
            pool_id=pool_id,
            client_id=client_id,
            client=client,
        )
        verifier = pad_hex(pow(srp_helper.g, x_value, srp_helper.big_n))
        return {
            "PasswordVerifier": base64.standard_b64encode(bytearray.fromhex(verifier)).decode("utf-8"),
            "Salt": base64.standard_b64encode(bytearray.fromhex(salt)).decode("utf-8"),
        }

    def auth(self):
        """Perform AWS Cognito authentication and obtain IoT credentials."""
        _LOGGER.debug("Starting Cognito auth")
        cognito_idp = boto3.client("cognito-idp", region_name=REGION)
        cognito_identity = boto3.client("cognito-identity", region_name=REGION)
        secret_hash = EdpSolarApi.get_secret_hash(self.username, CLIENT_ID, CLIENT_SECRET)
        auth_response = cognito_idp.initiate_auth(
            AuthFlow="USER_PASSWORD_AUTH",
            AuthParameters={
                "USERNAME": self.username,
                "PASSWORD": self.password,
                "SECRET_HASH": secret_hash,
            },
            ClientId=CLIENT_ID,
        )
        with self._lock:
            self.access_token = auth_response["AuthenticationResult"]["AccessToken"]
            self.id_token = auth_response["AuthenticationResult"]["IdToken"]
            self.refresh_token = auth_response["AuthenticationResult"]["RefreshToken"]
            self.device_key = auth_response["AuthenticationResult"]["NewDeviceMetadata"]["DeviceKey"]
            self.device_group_key = auth_response["AuthenticationResult"]["NewDeviceMetadata"]["DeviceGroupKey"]
            self.expiration = auth_response["AuthenticationResult"]["ExpiresIn"]
            self.experiation = self.expiration
            self.set_credentials_expiration(self.expiration)

        device_secret_verifier = EdpSolarApi.generate_device_secret_verifier(
            self.username,
            self.device_key,
            self.device_group_key,
            EdpSolarApi.generate_random_device_password(),
            USER_POOL_ID,
            CLIENT_ID,
            cognito_idp,
        )
        cognito_idp.confirm_device(
            AccessToken=self.access_token,
            DeviceKey=self.device_key,
            DeviceSecretVerifierConfig={
                "PasswordVerifier": device_secret_verifier["PasswordVerifier"],
                "Salt": device_secret_verifier["Salt"],
            },
            DeviceName="homeassistant",
        )

        # Step 2: Get AWS Identity and Credentials
        get_id_response = cognito_identity.get_id(
            IdentityPoolId=IDENTITY_POOL_ID,
            Logins={f"cognito-idp.{REGION}.amazonaws.com/{ID_USER_POOL}": self.id_token},
        )
        with self._lock:
            self.identity_id = get_id_response["IdentityId"]
        creds_response = cognito_identity.get_credentials_for_identity(
            IdentityId=self.identity_id,
            Logins={f"cognito-idp.{REGION}.amazonaws.com/{ID_USER_POOL}": self.id_token},
        )
        with self._lock:
            self.access_key = creds_response["Credentials"]["AccessKeyId"]
            self.secret_key = creds_response["Credentials"]["SecretKey"]
            self.session_token = creds_response["Credentials"]["SessionToken"]

        if self._mqtt_client:
            self._mqtt_client.configureIAMCredentials(
                self.access_key, self.secret_key, self.session_token
            )

        # Step 3: Get User ID
        user_response = cognito_idp.get_user(AccessToken=self.access_token)
        with self._lock:
            self.user_id = user_response["Username"]

        # Step 4: RevokeToken
        cognito_idp.revoke_token(
            Token=self.refresh_token,
            ClientId=CLIENT_ID,
            ClientSecret=CLIENT_SECRET,
        )

        # Step 5: InitiateAuth again (using username and password)
        secret_hash = EdpSolarApi.get_secret_hash(self.user_id, CLIENT_ID, CLIENT_SECRET)
        auth_response2 = cognito_idp.initiate_auth(
            AuthFlow="USER_PASSWORD_AUTH",
            AuthParameters={
                "USERNAME": self.user_id,
                "PASSWORD": self.password,
                "SECRET_HASH": secret_hash,
            },
            ClientId=CLIENT_ID,
        )
        with self._lock:
            self.access_token = auth_response2["AuthenticationResult"]["AccessToken"]
            self.id_token = auth_response2["AuthenticationResult"]["IdToken"]
            self.refresh_token = auth_response2["AuthenticationResult"]["RefreshToken"]
            self.device_key = auth_response2["AuthenticationResult"]["NewDeviceMetadata"]["DeviceKey"]
            self.device_group_key = auth_response2["AuthenticationResult"]["NewDeviceMetadata"]["DeviceGroupKey"]

        # Step 7: ConfirmDevice again
        device_secret_verifier = EdpSolarApi.generate_device_secret_verifier(
            self.user_id,
            self.device_key,
            self.device_group_key,
            EdpSolarApi.generate_random_device_password(),
            USER_POOL_ID,
            CLIENT_ID,
            cognito_idp,
        )

        cognito_idp.confirm_device(
            AccessToken=self.access_token,
            DeviceKey=self.device_key,
            DeviceSecretVerifierConfig={
                "PasswordVerifier": device_secret_verifier["PasswordVerifier"],
                "Salt": device_secret_verifier["Salt"],
            },
            DeviceName="homeassistant",
        )

        # Step 8: GetId again
        get_id_response2 = cognito_identity.get_id(
            IdentityPoolId=IDENTITY_POOL_ID,
            Logins={f"cognito-idp.{REGION}.amazonaws.com/{ID_USER_POOL}": self.id_token},
        )
        with self._lock:
            self.identity_id = get_id_response2["IdentityId"]

        # Step 9: GetCredentialsForIdentity again
        creds_response2 = cognito_identity.get_credentials_for_identity(
            IdentityId=self.identity_id,
            Logins={f"cognito-idp.{REGION}.amazonaws.com/{ID_USER_POOL}": self.id_token},
        )
        with self._lock:
            self.access_key = creds_response2["Credentials"]["AccessKeyId"]
            self.secret_key = creds_response2["Credentials"]["SecretKey"]
            self.session_token = creds_response2["Credentials"]["SessionToken"]

        if self._mqtt_client:
            self._mqtt_client.configureIAMCredentials(
                self.access_key, self.secret_key, self.session_token
            )

    def set_credentials_expiration(self, expires_in, current_time=None):
        """Record the absolute timestamp when current AWS credentials expire."""
        if expires_in is None:
            return
        now = time.time() if current_time is None else current_time
        self._credentials_expire_at = float(now) + float(expires_in)

    def is_credentials_expired(self, current_time=None, margin=300):
        """Check if AWS credentials are close to expiration or already expired."""
        if self._credentials_expire_at is None:
            return False
        now = time.time() if current_time is None else current_time
        return (self._credentials_expire_at - float(now)) <= float(margin)

    async def periodic_cognito(self):
        """Periodically refresh Cognito credentials before token expiration."""
        while not self._stop_event.is_set():
            try:
                now = time.time()
                if self._credentials_expire_at is not None:
                    # Target refresh 300 seconds (5 min) before expiration
                    sleep_seconds = self._credentials_expire_at - now - 300
                    # Bound sleep between 1s and 3500s
                    sleep_seconds = max(1.0, min(sleep_seconds, 3500.0))
                else:
                    sleep_seconds = 3500.0

                _LOGGER.debug("Cognito refresh sleeping for %.1f seconds", sleep_seconds)
                await asyncio.sleep(sleep_seconds)
                if self._stop_event.is_set():
                    break
                await self.hass.async_add_executor_job(self.auth)
            except asyncio.CancelledError:
                break
            except Exception as e:
                _LOGGER.error("Error refreshing Cognito credentials: %s", e)
                # Retry in 30 seconds after an error
                await asyncio.sleep(30)

    async def _async_retrieve_devices_and_modules(self):
        """Fetch houses, devices, and module metadata from EDP Cloud REST API."""
        _LOGGER.debug("Retrieving Houses")
        headers = {
            "Accept-Encoding": "gzip",
            "Authorization": self.id_token,
            "Connection": "Keep-Alive",
            "Content-Type": "application/json",
            "Host": "uiapi.emcp.edp.com",
            "User-Agent": "okhttp/5.0.0-alpha.14",
        }

        # Resolve session: prefer injected session, then async_get_clientsession, or fallback to aiohttp.ClientSession
        session = self.session
        close_session = False
        if session is None:
            if self.hass:
                try:
                    from homeassistant.helpers.aiohttp_client import async_get_clientsession
                    session = async_get_clientsession(self.hass)
                except Exception:
                    session = None
            if session is None:
                import aiohttp
                session = aiohttp.ClientSession()
                close_session = True

        try:
            # Step 4: Get House ID
            url = "https://uiapi.emcp.edp.com/equipment/houses"
            async with session.get(url, headers=headers) as resp:
                house = await resp.json()
            house_id = house["houses"][0]["houseId"]

            # Step 5: Get Devices and Modules
            _LOGGER.debug("Retrieving Devices")
            url = f"https://uiapi.emcp.edp.com/equipment/houses/{house_id}/device"
            async with session.get(url, headers=headers) as resp:
                devices = await resp.json()

            device_ids = [device["deviceLocalId"] for device in devices]

            url = f"https://uiapi.emcp.edp.com/equipment/houses/{house_id}/modules"
            async with session.get(url, headers=headers) as resp:
                modules = await resp.json()
            module_map = {module["deviceId"]: module for module in modules.get("Modules", [])}
        finally:
            if close_session and session is not None:
                await session.close()

        available_devices = {}
        prod_status = "offline"
        grid_status = "offline"

        for device in devices:
            device_id = device["deviceId"]
            module = module_map.get(device_id)
            device_type = DeviceConfig.NOT_CONFIGURED.name
            status = "offline"
            serial_number = None

            if module:
                groups = module.get("groups", [])
                if "PRODUCTION_METER" in groups:
                    device_type = DeviceConfig.PRODUCTION.name
                elif "CONSUMPTION_METER" in groups:
                    device_type = DeviceConfig.GRID.name

                status = module.get("connectivityState", "offline")
                serial_number = module.get("serialNumber")

            if device_type == DeviceConfig.PRODUCTION.name:
                prod_status = status
            elif device_type == DeviceConfig.GRID.name:
                grid_status = status

            available_devices[device["deviceLocalId"]] = {
                "device_id": device["deviceId"],
                "deviceLocalId": device["deviceLocalId"],
                "type": device["type"],
                "device_type": device_type,
                "status": status,
                "serialNumber": serial_number,
                "last_seen": None,
                "is_stale": (status.lower() == "offline"),
            }

        _LOGGER.debug("Available devices loaded: %s", available_devices)

        with self._lock:
            self.available_device_ids = device_ids
            self.available_devices = available_devices
            self.house_id = house_id
            self.production_status = prod_status
            self.grid_status = grid_status

            # If device is reported offline from REST metadata, ensure initial values are 0
            if prod_status.lower() == "offline":
                self.instant_power_produced = 0
            if grid_status.lower() == "offline":
                self.instant_power_from_grid = 0
                self.instant_power_injected = 0

    def custom_disconnect_callback(self, client, userdata, rc):
        """Handle MQTT disconnection."""
        _LOGGER.debug("Disconnected from AWS IoT Core with result code: %s", rc)
        if rc != 0 and not self._stop_event.is_set():
            _LOGGER.debug("Unexpected disconnect. Scheduling reactive reconnection...")
            if self.hass and hasattr(self.hass, "loop") and self.hass.loop.is_running():
                self.hass.loop.call_soon_threadsafe(
                    lambda: self.hass.async_create_task(self.async_reconnect_mqtt())
                )

    async def async_reconnect_mqtt(self):
        """Re-authenticate if tokens expired and reconnect to AWS IoT Core."""
        if self._stop_event.is_set():
            return
        _LOGGER.info("Initiating MQTT reconnection to AWS IoT Core...")
        try:
            # Check if credentials are near expiration or expired
            if self.is_credentials_expired(margin=60):
                _LOGGER.info("Credentials expired or expiring soon; refreshing auth before reconnecting...")
                await self.hass.async_add_executor_job(self.auth)

            if self._mqtt_client:
                try:
                    await self.hass.async_add_executor_job(self._mqtt_client.disconnect)
                except Exception:
                    pass

            with self._lock:
                access_key = self.access_key
                secret_key = self.secret_key
                session_token = self.session_token

            if self._mqtt_client:
                self._mqtt_client.configureIAMCredentials(access_key, secret_key, session_token)
                await self.hass.async_add_executor_job(self._mqtt_client.connect)
                await self.hass.async_add_executor_job(self.subscribeToTopics)
            else:
                await self.hass.async_add_executor_job(self._setup_mqtt)
                await self.hass.async_add_executor_job(self.subscribeToTopics)
            _LOGGER.info("Successfully reconnected to AWS IoT MQTT.")
        except Exception as e:
            _LOGGER.error("MQTT reconnection failed: %s", e)

    def _setup_mqtt(self):
        """Configure and connect to AWS IoT MQTT broker."""
        _LOGGER.debug("Starting MQTT")
        current_dir = os.path.dirname(os.path.abspath(__file__))
        ca_path = os.path.join(current_dir, "certificates/AmazonRootCA1.pem")
        mqtt_client = AWSIoTMQTTClient(str(uuid.uuid4()), useWebsocket=True)
        mqtt_client.configureEndpoint(IOT_HOST, 443)
        mqtt_client.configureCredentials(ca_path)
        with self._lock:
            access_key = self.access_key
            secret_key = self.secret_key
            session_token = self.session_token
        mqtt_client.configureIAMCredentials(access_key, secret_key, session_token)
        mqtt_client.onDisconnect = self.custom_disconnect_callback
        mqtt_client.connect()
        self._mqtt_client = mqtt_client

    def _check_staleness_locked(self, current_time):
        """
        Check for stale devices and reset frozen values to 0.
        Must be called with self._lock acquired.
        Returns True if any state value changed.
        """
        changed = False

        # Identify all configured meters
        prod_devices = [
            d for d in self.available_devices.values()
            if d.get("device_type") == DeviceConfig.PRODUCTION.name
        ]
        grid_devices = [
            d for d in self.available_devices.values()
            if d.get("device_type") == DeviceConfig.GRID.name
        ]

        # 1. Check PRODUCTION meters
        for dev in prod_devices:
            last_seen = dev.get("last_seen")
            status = str(dev.get("status", "")).lower()
            is_timed_out = (
                (last_seen is not None and (current_time - last_seen) > self.stale_timeout)
                or (last_seen is None and status == "offline")
            )
            is_stale = is_timed_out or (status == "offline")

            if is_stale:
                if not dev.get("is_stale", False):
                    dev["is_stale"] = True
                    dev["status"] = "offline"
                    self.production_status = "offline"
                    _LOGGER.warning(
                        "Production meter '%s' is offline/stale (last seen: %s). Resetting power to 0 W.",
                        dev.get("deviceLocalId"),
                        f"{current_time - last_seen:.1f}s ago" if last_seen else "never",
                    )

                if self.instant_power_produced != 0:
                    self.instant_power_produced = 0
                    self.energy_produced.add_point(current_time, 0, max_interval=self.stale_timeout * 2)
                    changed = True
                else:
                    # Keep timestamp anchored at 0 so no offline gaps build up
                    self.energy_produced.add_point(current_time, 0, max_interval=self.stale_timeout * 2)

        # 2. Check GRID meters
        for dev in grid_devices:
            last_seen = dev.get("last_seen")
            status = str(dev.get("status", "")).lower()
            is_timed_out = (
                (last_seen is not None and (current_time - last_seen) > self.stale_timeout)
                or (last_seen is None and status == "offline")
            )
            is_stale = is_timed_out or (status == "offline")

            if is_stale:
                if not dev.get("is_stale", False):
                    dev["is_stale"] = True
                    dev["status"] = "offline"
                    self.grid_status = "offline"
                    _LOGGER.warning(
                        "Grid meter '%s' is offline/stale (last seen: %s). Resetting power to 0 W.",
                        dev.get("deviceLocalId"),
                        f"{current_time - last_seen:.1f}s ago" if last_seen else "never",
                    )

                if self.instant_power_from_grid != 0 or self.instant_power_injected != 0:
                    self.instant_power_from_grid = 0
                    self.instant_power_injected = 0
                    self.energy_from_grid.add_point(current_time, 0, max_interval=self.stale_timeout * 2)
                    self.energy_injected.add_point(current_time, 0, max_interval=self.stale_timeout * 2)
                    changed = True
                else:
                    self.energy_from_grid.add_point(current_time, 0, max_interval=self.stale_timeout * 2)
                    self.energy_injected.add_point(current_time, 0, max_interval=self.stale_timeout * 2)

        # 3. Recalculate house consumption if any value changed or needs update
        if changed:
            if (
                self.instant_power_produced is not None
                and self.instant_power_from_grid is not None
                and self.instant_power_injected is not None
            ):
                new_consumed = max(
                    0,
                    self.instant_power_produced + self.instant_power_from_grid - self.instant_power_injected,
                )
                self.instant_power_consumed = new_consumed
                self.energy_consumed.add_point(current_time, new_consumed, max_interval=self.stale_timeout * 2)

        return changed

    async def async_check_staleness(self):
        """Asynchronously verify telemetry timeout without blocking event loop."""
        current_time = time.time()
        with self._lock:
            changed = self._check_staleness_locked(current_time)

        if changed:
            await self.async_send_signal()

    def custom_callback(self, client, userdata, message):
        """MQTT message handler for real-time telemetry and module status changes."""
        try:
            payload = json.loads(message.payload.decode())
        except Exception as e:
            _LOGGER.error("Failed to decode MQTT payload on %s: %s", message.topic, e)
            return

        current_time = time.time()

        # Handle topic /fromDev/module/changed
        if message.topic.endswith("/fromDev/module/changed"):
            with self._lock:
                for key, dev in self.available_devices.items():
                    if key in message.topic:
                        new_state = None
                        if isinstance(payload, dict):
                            new_state = payload.get("connectivityState") or payload.get("status")
                            if not new_state and "data" in payload and isinstance(payload["data"], list) and payload["data"]:
                                new_state = payload["data"][0].get("connectivityState") or payload["data"][0].get("status")

                        if new_state:
                            dev["status"] = new_state
                            if dev["device_type"] == DeviceConfig.PRODUCTION.name:
                                self.production_status = new_state
                            elif dev["device_type"] == DeviceConfig.GRID.name:
                                self.grid_status = new_state

                            _LOGGER.debug("Device %s status changed to %s via MQTT", key, new_state)
                            if str(new_state).lower() == "offline":
                                self._check_staleness_locked(current_time)
                                self._dispatch_signal_safely()
                        break
            return

        # Handle topic /fromDev/realtime
        if message.topic.endswith("/fromDev/realtime") and "data" in payload and len(payload["data"]) > 0:
            with self._lock:
                device = None
                for key, dev in self.available_devices.items():
                    if key in message.topic:
                        device = dev
                        break

                if device is not None:
                    was_stale = device.get("is_stale", False)
                    device["last_seen"] = current_time
                    device["status"] = "online"
                    device["is_stale"] = False

                    state_vars = payload["data"][0].get("stateVariables", {})

                    if device["device_type"] == DeviceConfig.GRID.name:
                        self.grid_status = "online"
                        self.grid_last_seen = current_time

                        if "emeter:power_aminus" in state_vars:
                            self.instant_power_injected = max(0, state_vars["emeter:power_aminus"])
                            self.energy_injected.add_point(
                                current_time, self.instant_power_injected, max_interval=self.stale_timeout * 2
                            )
                        if "emeter:power_aplus" in state_vars:
                            self.instant_power_from_grid = max(0, state_vars["emeter:power_aplus"])
                            self.energy_from_grid.add_point(
                                current_time, self.instant_power_from_grid, max_interval=self.stale_timeout * 2
                            )

                    elif device["device_type"] == DeviceConfig.PRODUCTION.name:
                        self.production_status = "online"
                        self.production_last_seen = current_time

                        if "emeter:power_aminus" in state_vars:
                            self.instant_power_produced = max(0, state_vars["emeter:power_aminus"])
                            self.energy_produced.add_point(
                                current_time, self.instant_power_produced, max_interval=self.stale_timeout * 2
                            )

                    if (
                        self.instant_power_produced is not None
                        and self.instant_power_from_grid is not None
                        and self.instant_power_injected is not None
                    ):
                        self.instant_power_consumed = max(
                            0,
                            self.instant_power_produced + self.instant_power_from_grid - self.instant_power_injected,
                        )
                        self.energy_consumed.add_point(
                            current_time, self.instant_power_consumed, max_interval=self.stale_timeout * 2
                        )

                    _LOGGER.debug(
                        "Power Produced: %s | Power From Grid: %s | Power To Grid: %s | Consumed: %s",
                        self.instant_power_produced,
                        self.instant_power_from_grid,
                        self.instant_power_injected,
                        self.instant_power_consumed,
                    )

            self._dispatch_signal_safely()

    def subscribeToTopics(self):
        """Subscribe to real-time and module state MQTT topics for all available devices."""
        with self._lock:
            devices = list(self.available_devices.values())

        for device in devices:
            for topic_type in ["fromDev/realtime", "fromDev/module/changed"]:
                topic = f'{device["type"]}/{device["deviceLocalId"]}/{topic_type}'
                _LOGGER.debug("Subscribing to MQTT topic %s", topic)
                self._mqtt_client.subscribe(topic, 1, self.custom_callback)

    async def periodic_task(self):
        """Periodic background task running on Home Assistant event loop."""
        while not self._stop_event.is_set():
            try:
                # 1. Staleness watchdog: reset any timed out meters to 0 W and notify HA
                await self.async_check_staleness()

                # 2. Publish real-time activation request to each device
                with self._lock:
                    devices = list(self.available_devices.values())

                for device in devices:
                    try:
                        activate_msg = {
                            "id": str(uuid.uuid4()),
                            "operationType": "realtime",
                            "messageType": "request",
                            "data": {"timeout": 10},
                        }
                        topic = f'{device["type"]}/{device["deviceLocalId"]}/toDev/realtime'
                        _LOGGER.debug("Republishing message request MQTT to %s", topic)
                        if self._mqtt_client:
                            self._mqtt_client.publish(topic, json.dumps(activate_msg), 1)
                    except Exception as dev_err:
                        _LOGGER.warning("Could not reach device %s: %s", device.get("deviceLocalId"), dev_err)

            except asyncio.CancelledError:
                break
            except Exception as err:
                _LOGGER.critical("General MQTT error in periodic_task: %s", err, exc_info=True)
                try:
                    await self.async_reconnect_mqtt()
                except Exception as reconnect_err:
                    _LOGGER.error("Failed to recover MQTT connection: %s", reconnect_err)

            await asyncio.sleep(10)

    async def async_authenticate_and_subscribe(self):
        """Main entrypoint: runs blocking auth and REST calls, sets up MQTT and loops."""
        await self.hass.async_add_executor_job(self.auth)
        await self._async_retrieve_devices_and_modules()
        await self.hass.async_add_executor_job(self._setup_mqtt)
        await self.hass.async_add_executor_job(self.subscribeToTopics)

        cognito_task = self.hass.loop.create_task(self.periodic_cognito())
        periodic_task = self.hass.loop.create_task(self.periodic_task())
        self._background_tasks.extend([cognito_task, periodic_task])

    async def _authenticate_and_subscribe(self):
        """Wrapper for async_authenticate_and_subscribe."""
        await self.async_authenticate_and_subscribe()

    def get_values(self):
        """Thread-safe retrieval of all sensor values."""
        with self._lock:
            return {
                "instant_power_produced": self.instant_power_produced,
                "instant_power_consumed": self.instant_power_consumed,
                "instant_power_from_grid": self.instant_power_from_grid,
                "instant_power_injected": self.instant_power_injected,
                "available_device_ids": list(self.available_device_ids),
                "available_devices": {k: dict(v) for k, v in self.available_devices.items()},
                "house_id": self.house_id,
                "user_id": self.user_id,
                "production_status": self.production_status,
                "grid_status": self.grid_status,
                "production_last_seen": self.production_last_seen,
                "grid_last_seen": self.grid_last_seen,
                "energy_consumed": self.energy_consumed.get_sum(),
                "energy_injected": self.energy_injected.get_sum(),
                "energy_from_grid": self.energy_from_grid.get_sum(),
                "energy_produced": self.energy_produced.get_sum(),
            }
