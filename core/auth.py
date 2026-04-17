"""
Autenticación Microsoft para Minecraft.
Usa el flujo de Device Code con el endpoint de live.com
compatible con el client_id público 00000000402b5328.
"""
import os, json, time, uuid, logging, webbrowser
from typing import Optional, Callable
import requests

log = logging.getLogger("tinker.auth")

MS_CLIENT_ID   = "00000000402b5328"
MS_DEVICE_URL  = "https://login.live.com/oauth20_connect.srf"
MS_TOKEN_URL   = "https://login.live.com/oauth20_token.srf"
XBL_AUTH_URL   = "https://user.auth.xboxlive.com/user/authenticate"
XSTS_AUTH_URL  = "https://xsts.auth.xboxlive.com/xsts/authorize"
MC_AUTH_URL    = "https://api.minecraftservices.com/authentication/login_with_xbox"
MC_PROFILE_URL = "https://api.minecraftservices.com/minecraft/profile"
MC_ENTITLEMENT = "https://api.minecraftservices.com/entitlements/mcstore"
HEADERS        = {"Content-Type": "application/json", "Accept": "application/json"}


class AuthResult:
    def __init__(self):
        self.success       = False
        self.offline       = False
        self.username      = ""
        self.uuid          = ""
        self.access_token  = ""
        self.refresh_token = ""
        self.error         = ""

    def to_dict(self):   return self.__dict__

    @classmethod
    def from_dict(cls, d):
        r = cls(); r.__dict__.update(d); return r


class MicrosoftAuth:
    def __init__(self, on_progress: Optional[Callable[[str], None]] = None):
        self._progress = on_progress or (lambda m: None)

    def _msg(self, m: str):
        self._progress(m)
        log.info(m)

    def authenticate(self) -> AuthResult:
        result = AuthResult()
        try:
            # ── Paso 1: Solicitar device code ────────────────────────────────
            self._msg("Iniciando autenticación con Microsoft...")
            r = requests.post(
                MS_DEVICE_URL,
                data={
                    "client_id":     MS_CLIENT_ID,
                    "scope":         "service::user.auth.xboxlive.com::MBI_SSL",
                    "response_type": "device_code",
                },
                headers={"Content-Type": "application/x-www-form-urlencoded"},
                timeout=30,
            )

            if r.status_code != 200:
                # Intentar leer el error de la respuesta
                try:
                    err_detail = r.json().get("error_description", r.text[:200])
                except Exception:
                    err_detail = r.text[:200]
                result.error = (
                    f"Microsoft rechazó la solicitud (HTTP {r.status_code}).\n"
                    f"Detalle: {err_detail}\n"
                    f"Verifica tu conexión a internet."
                )
                return result

            data = r.json()
            device_code      = data["device_code"]
            user_code        = data["user_code"]
            verification_url = data.get("verification_uri", "https://microsoft.com/devicelogin")
            interval         = int(data.get("interval", 5))
            expires_in       = int(data.get("expires_in", 900))

            # ── Paso 2: Mostrar código ────────────────────────────────────────
            self._msg(f"Código: {user_code} — Abriendo navegador...")
            webbrowser.open(verification_url)
            self._msg(f"Ingresa el código  {user_code}  en el navegador")

            # ── Paso 3: Esperar confirmación ─────────────────────────────────
            elapsed = 0
            ms_token_data = None

            while elapsed < expires_in:
                time.sleep(interval)
                elapsed += interval

                poll = requests.post(
                    MS_TOKEN_URL,
                    data={
                        "client_id":   MS_CLIENT_ID,
                        "device_code": device_code,
                        "grant_type":  "urn:ietf:params:oauth:grant-type:device_code",
                    },
                    headers={"Content-Type": "application/x-www-form-urlencoded"},
                    timeout=30,
                )

                poll_data = poll.json()
                error = poll_data.get("error", "")

                if error == "authorization_pending":
                    remaining = expires_in - elapsed
                    self._msg(f"Esperando login... ({remaining}s) | Código: {user_code}")
                    continue
                elif error == "slow_down":
                    interval += 5
                    continue
                elif error in ("expired_token", "code_expired"):
                    result.error = "El código expiró. Cierra y vuelve a intentarlo."
                    return result
                elif error == "access_denied":
                    result.error = "Cancelaste el inicio de sesión."
                    return result
                elif "access_token" in poll_data:
                    ms_token_data = poll_data
                    break
                else:
                    result.error = f"Error: {poll_data.get('error_description', error)}"
                    return result

            if not ms_token_data:
                result.error = "Tiempo agotado (15 min). Inténtalo de nuevo."
                return result

            # ── Paso 4: Xbox Live ─────────────────────────────────────────────
            self._msg("Autenticando con Xbox Live...")
            xbl = self._auth_xbl(ms_token_data["access_token"])
            if not xbl:
                result.error = "Error con Xbox Live. ¿Tu cuenta tiene Xbox asociado?"
                return result

            # ── Paso 5: XSTS ──────────────────────────────────────────────────
            self._msg("Obteniendo token XSTS...")
            xsts = self._auth_xsts(xbl["token"])
            if not xsts:
                result.error = (
                    "Error XSTS. Causas posibles:\n"
                    "• La cuenta no tiene Xbox Live\n"
                    "• Cuenta de menor sin permiso familiar\n"
                    "• Xbox Live no disponible en tu región"
                )
                return result

            # ── Paso 6: Token Minecraft ───────────────────────────────────────
            self._msg("Obteniendo acceso a Minecraft...")
            mc_token = self._auth_minecraft(xbl["userhash"], xsts["token"])
            if not mc_token:
                result.error = "Error al obtener token de Minecraft."
                return result

            # ── Paso 7: Verificar licencia ────────────────────────────────────
            self._msg("Verificando licencia de Minecraft Java Edition...")
            if not self._check_ownership(mc_token):
                result.error = (
                    "Esta cuenta no tiene Minecraft: Java Edition.\n"
                    "Debes comprarlo en minecraft.net"
                )
                return result

            # ── Paso 8: Perfil ────────────────────────────────────────────────
            self._msg("Obteniendo perfil del jugador...")
            profile = self._get_profile(mc_token)
            if not profile:
                result.error = "No se pudo obtener el perfil. Intenta de nuevo."
                return result

            result.success       = True
            result.offline       = False
            result.username      = profile["name"]
            result.uuid          = profile["id"]
            result.access_token  = mc_token
            result.refresh_token = ms_token_data.get("refresh_token", "")
            self._msg(f"¡Sesión iniciada como {result.username}!")
            return result

        except requests.exceptions.ConnectionError:
            result.error = "Sin conexión a internet. Verifica tu red e inténtalo de nuevo."
            return result
        except Exception as e:
            log.error(f"Error en autenticación: {e}", exc_info=True)
            result.error = f"Error inesperado: {e}"
            return result

    def _auth_xbl(self, ms_access_token: str) -> Optional[dict]:
        try:
            r = requests.post(XBL_AUTH_URL, json={
                "Properties": {
                    "AuthMethod": "RPS",
                    "SiteName":   "user.auth.xboxlive.com",
                    "RpsTicket":  ms_access_token,
                },
                "RelyingParty": "http://auth.xboxlive.com",
                "TokenType":    "JWT",
            }, headers=HEADERS, timeout=30)
            r.raise_for_status()
            d = r.json()
            return {"token": d["Token"], "userhash": d["DisplayClaims"]["xui"][0]["uhs"]}
        except Exception as e:
            log.error(f"XBL error: {e}"); return None

    def _auth_xsts(self, xbl_token: str) -> Optional[dict]:
        try:
            r = requests.post(XSTS_AUTH_URL, json={
                "Properties": {
                    "SandboxId":  "RETAIL",
                    "UserTokens": [xbl_token],
                },
                "RelyingParty": "rp://api.minecraftservices.com/",
                "TokenType":    "JWT",
            }, headers=HEADERS, timeout=30)
            if r.status_code == 401:
                xerr = r.json().get("XErr", 0)
                msgs = {
                    2148916233: "Crea una cuenta en xbox.com primero.",
                    2148916235: "Xbox Live no disponible en tu país.",
                    2148916236: "Cuenta necesita verificación de edad.",
                    2148916237: "Cuenta necesita verificación de edad.",
                    2148916238: "Cuenta de menor sin cuenta familiar Xbox.",
                }
                log.error(f"XSTS XErr: {xerr} — {msgs.get(xerr, '?')}")
                return None
            r.raise_for_status()
            return {"token": r.json()["Token"]}
        except Exception as e:
            log.error(f"XSTS error: {e}"); return None

    def _auth_minecraft(self, userhash: str, xsts_token: str) -> Optional[str]:
        try:
            r = requests.post(MC_AUTH_URL,
                json={"identityToken": f"XBL3.0 x={userhash};{xsts_token}"},
                headers=HEADERS, timeout=30)
            r.raise_for_status()
            return r.json().get("access_token")
        except Exception as e:
            log.error(f"MC auth error: {e}"); return None

    def _check_ownership(self, mc_token: str) -> bool:
        try:
            r = requests.get(MC_ENTITLEMENT,
                headers={"Authorization": f"Bearer {mc_token}"}, timeout=15)
            r.raise_for_status()
            items = r.json().get("items", [])
            return any(i.get("name") in ("product_minecraft", "game_minecraft") for i in items)
        except Exception as e:
            log.error(f"Ownership error: {e}"); return False

    def _get_profile(self, mc_token: str) -> Optional[dict]:
        try:
            r = requests.get(MC_PROFILE_URL,
                headers={"Authorization": f"Bearer {mc_token}"}, timeout=15)
            r.raise_for_status()
            return r.json()
        except Exception as e:
            log.error(f"Profile error: {e}"); return None


# ── Offline ───────────────────────────────────────────────────────────────────

def create_offline_session(username: str) -> AuthResult:
    r = AuthResult()
    r.success      = True
    r.offline      = True
    r.username     = username
    r.uuid         = str(uuid.uuid3(uuid.NAMESPACE_DNS, f"OfflinePlayer:{username}"))
    r.access_token = "offline_token"
    return r


# ── Sesión persistente ────────────────────────────────────────────────────────

from core.config import LAUNCHER_DATA
SESSION_FILE = os.path.join(LAUNCHER_DATA, "session.json")

def save_session(result: AuthResult):
    try:
        with open(SESSION_FILE, "w") as f:
            json.dump(result.to_dict(), f, indent=2)
    except Exception as e:
        log.error(f"Error guardando sesión: {e}")

def load_session() -> Optional[AuthResult]:
    try:
        if not os.path.exists(SESSION_FILE):
            return None
        with open(SESSION_FILE) as f:
            data = json.load(f)
        r = AuthResult.from_dict(data)
        return r if r.success else None
    except Exception:
        return None

def clear_session():
    try:
        if os.path.exists(SESSION_FILE):
            os.remove(SESSION_FILE)
    except Exception:
        pass
