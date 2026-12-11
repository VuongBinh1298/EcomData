import hashlib
import hmac

from app.connectors import lazada, shopee, tiktok


def test_shopee_sign_base_string():
    got = shopee.sign("key", 1001, "/api/v2/order/get_order_list", 1700000000, "tok", 42)
    exp = hmac.new(b"key", b"1001/api/v2/order/get_order_list1700000000tok42", hashlib.sha256).hexdigest()
    assert got == exp


def test_lazada_sign_sorted_uppercase():
    got = lazada.sign("sec", "/orders/get", {"b": "2", "a": "1"})
    exp = hmac.new(b"sec", b"/orders/geta1b2", hashlib.sha256).hexdigest().upper()
    assert got == exp


def test_tiktok_sign_excludes_token_and_wraps_secret():
    params = {"timestamp": "1", "app_key": "k", "access_token": "x", "sign": "y"}
    got = tiktok.sign("s", "/order/202309/orders/search", params, '{"a":1}')
    base = 's/order/202309/orders/searchapp_keyktimestamp1{"a":1}s'
    assert got == hmac.new(b"s", base.encode(), hashlib.sha256).hexdigest()
