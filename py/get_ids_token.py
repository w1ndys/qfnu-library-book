from bs4 import BeautifulSoup
import requests
import time
from ids_utils.passwd_encrypt import generate_encrypted_password
from ids_utils.slider_captcha import solve_slider

# from ids_utils.captcha_ocr import get_ocr_res
import logging

session = requests.session()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("开始打印日志")

LOGIN_URI = "http://ids.qfnu.edu.cn/authserver/login?service=http%3A%2F%2Flibyy.qfnu.edu.cn%2Fapi%2Fcas%2Fcas"

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/117.0.5938.63 Safari/537.36"
)


def get_salt_and_execution():
    """
    获取盐值和执行数据

    Returns:
        tuple: (盐值, 执行数据)
    """
    headers = {"User-Agent": UA, "Referer": "http://libyy.qfnu.edu.cn/"}
    response_data = session.get(url=LOGIN_URI, headers=headers).text
    soup_decoded_data = BeautifulSoup(response_data, "html.parser")
    execution_data = soup_decoded_data.find(id="execution").get("value")
    salt_data = soup_decoded_data.find(id="pwdEncryptSalt").get("value")
    return salt_data, execution_data


def captcha_check(username):
    """
    检查是否需要验证码

    Args:
        username (str): 用户名

    Returns:
        bool: 是否需要验证码
    """
    uri = "http://ids.qfnu.edu.cn/authserver/checkNeedCaptcha.htl"
    headers = {"User-Agent": UA}
    data = {"username": username, "_": int(round(time.time() * 1000))}
    res = session.get(url=uri, params=data, headers=headers)
    return "true" in res.text


def get_captcha():
    """
    获取验证码

    Returns:
        bytes: 验证码图片的字节内容
    """
    uri = "http://ids.qfnu.edu.cn/authserver/getCaptcha.htl?" + str(
        int(round(time.time() * 1000))
    )
    headers = {"User-Agent": UA}
    res = session.get(url=uri, headers=headers)
    return res.content


def pass_slider(max_rounds=4):
    """Clear the slider challenge that now gates the CAS login form.

    The challenge is bound to this session, so it must be solved after the login
    page has been fetched and before the form is posted. A failed verify does not
    invalidate the challenge, and `solve_slider` already sweeps outward from its
    own estimate, so a round is only repeated when the estimate was off by more
    than the sweep radius.

    Returns True once the server answers errorCode 1.
    """
    for i in range(max_rounds):
        try:
            res = solve_slider(session)
        except Exception as e:
            logger.error("[X]------滑块求解异常: %s", e)
            time.sleep(1)
            continue
        if res.get("errorCode") == 1:
            dbg = res.get("_debug", {})
            logger.info(
                "[-]------滑块通过 (第 %s 次提交, move=%s)",
                dbg.get("attempts"),
                dbg.get("move"),
            )
            return True
        dbg = res.get("_debug", {})
        logger.warning(
            "[-]------滑块第 %s 轮未通过, estimate=%s 已试 %s 个值",
            i + 1,
            dbg.get("estimate"),
            dbg.get("attempts"),
        )
        time.sleep(0.6)
    return False


def get_token(username, password):
    """
    获取用户 Token

    Args:
        username (str): 用户名
        password (str): 密码

    Returns:
        str: 用户 Token
    """
    cap_res = ""
    salt, execution_data = get_salt_and_execution()

    # The CAS login form is gated by a slider captcha. Solve it on this same
    # session before posting, otherwise the POST is rejected.
    if not pass_slider():
        logger.error("[X]------滑块验证未通过，登录中止")
        return None

    enc_passwd = generate_encrypted_password(password, salt)
    headers = {
        "User-Agent": UA,
        "Referer": LOGIN_URI,
        "Content-Type": "application/x-www-form-urlencoded",
    }
    data = {
        "username": username,
        "password": enc_passwd,
        "captcha": cap_res,
        "_eventId": "submit",
        "cllt": "userNameLogin",
        "dllt": "generalLogin",
        "lt": "",
        "execution": execution_data,
    }

    res = session.post(url=LOGIN_URI, headers=headers, data=data, allow_redirects=False)
    if "Location" not in res.headers:
        logger.error("[X]------登录失败, 状态码 %s", res.status_code)
        return None
    return res.headers["Location"]


if __name__ == "__main__":
    get_token("", "")
