import logging
import sys
from urllib.parse import parse_qs, urlsplit

from get_ids_token import get_token, session, UA

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

CAS_URL = "http://libyy.qfnu.edu.cn/api/cas/cas"
CAS_USER_URL = "http://libyy.qfnu.edu.cn/api/cas/user"


def has_cas_ticket(location):
    """Check that a CAS redirect contains a nonempty library service ticket."""
    if not location:
        return False
    url = urlsplit(location)
    return (
        url.hostname == "libyy.qfnu.edu.cn"
        and url.path.rstrip("/") == "/api/cas/cas"
        and bool(parse_qs(url.query).get("ticket"))
    )


def exchange_ticket(ids_token):
    """Exchange an issued service ticket on the IDS login session."""
    if not has_cas_ticket(ids_token):
        logger.error("CAS 登录未返回图书馆服务票据")
        return None, None

    headers = {"User-Agent": UA}
    try:
        # First consume the service ticket, then ask the library for its CAS token.
        first = session.get(
            url=ids_token, headers=headers, allow_redirects=False, timeout=20
        )
        if first.status_code >= 400:
            logger.error("图书馆票据交换失败，HTTP %s", first.status_code)
            return None, None
        response = session.get(
            url=CAS_URL, headers=headers, allow_redirects=False, timeout=20
        )
        location = response.headers.get("Location", "")
        if response.status_code >= 400 or len(location) < 32:
            logger.error("图书馆 CAS 登录未返回令牌，HTTP %s", response.status_code)
            return None, None
        cas_token = location[-32:]

        response = session.post(
            url=CAS_USER_URL,
            headers=headers,
            json={"cas": cas_token},
            timeout=20,
        )
        response.raise_for_status()
        member = response.json().get("member") or {}
        name, token = member.get("name"), member.get("token")
        if not isinstance(token, str) or not token:
            logger.error("图书馆未返回有效 Bearer Token")
            return None, None
        return name, token
    except Exception as exc:
        logger.error("图书馆票据交换异常：%s", type(exc).__name__)
        return None, None


def get_bearer_token(username, password):
    """获取 CAS 登录的 Bearer Token，返回 (姓名, Token)。"""
    if not username or not password:
        logger.error("CAS 登录缺少账号或密码")
        return None, None
    try:
        return exchange_ticket(get_token(username, password))
    except Exception as exc:
        logger.error("CAS 登录异常：%s", type(exc).__name__)
        return None, None


if __name__ == "__main__":
    from config_loader import load_config

    config = load_config()
    _, token = get_bearer_token(config["USERNAME"], config["PASSWORD"])
    print("获取 Bearer Token 成功" if token else "获取 Bearer Token 失败")
    sys.exit(0 if token else 1)
