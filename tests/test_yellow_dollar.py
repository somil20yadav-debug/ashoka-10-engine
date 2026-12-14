from core.linters.yellow_dollar import YellowDollarScanner


def test_green_dollar_clean_text():
    scanner = YellowDollarScanner()
    res = scanner.scan_text("The ancient library preserved scrolls on astronomy and trade routes.")
    assert res["status"] == "GREEN_DOLLAR"
    assert res["risk_score"] == 0
    assert res["violations_found"] == 0
    assert "rule of thumb" in res["heuristic_note"].lower()


def test_inflections_and_sanitization_are_accurate():
    scanner = YellowDollarScanner()
    res = scanner.scan_text("The invaders would slaughter the garrison and behead the commander.")
    assert res["violations_found"] == 2
    assert res["risk_score"] == 30  # 2 * HIGH (15)
    assert res["status"] == "YELLOW_DOLLAR_RISK"
    preview = res["sanitized_script_preview"]
    assert "decimate" in preview
    assert "publicly execute" in preview
    assert "[REVISE:" not in preview


def test_critical_triggers_escalate_to_demonetization_alert():
    scanner = YellowDollarScanner()
    res = scanner.scan_text("The report documented genocide and ethnic cleansing across the province.")
    assert res["risk_score"] == 60  # 2 * CRITICAL (30)
    assert res["status"] == "DEMONETIZATION_ALERT"
