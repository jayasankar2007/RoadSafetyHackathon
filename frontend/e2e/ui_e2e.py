"""Click through one complete case in a real browser, as every role.

Needs the backend on :8000 with fresh demo data and the frontend on :5173:
    pip install playwright && playwright install chromium
    python e2e/ui_e2e.py
"""
import sys
from playwright.sync_api import sync_playwright, expect

URL = "http://localhost:5173"
import os
SHOTS = os.environ.get("SHOTS", "screenshots")
os.makedirs(SHOTS, exist_ok=True)
errors = []

def ctx(browser, mobile=False):
    c = browser.new_context(viewport={"width": 390, "height": 844} if mobile
                            else {"width": 1280, "height": 860},
                            device_scale_factor=1)
    page = c.new_page()
    page.on("console", lambda m: errors.append(f"{m.type}: {m.text}") if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
    return page

def login(page, email):
    page.goto(f"{URL}/login")
    page.fill("input[type=email]", email)
    page.fill("input[type=password]", "Demo@1234")
    page.get_by_role("button", name="Sign in").click()
    page.wait_for_url(lambda u: "/login" not in u)

with sync_playwright() as p:
    b = p.chromium.launch()

    page = ctx(b)
    page.goto(f"{URL}/login"); page.screenshot(path=f"{SHOTS}/01_login.png")
    login(page, "doctor@demo.ror")
    page.get_by_role("link", name="+ New head-injury case").click()
    page.get_by_label("Injury", exact=True).fill("Two-wheeler rider hit by lorry, no helmet")
    page.get_by_label("Age (years)").fill("27")
    page.get_by_role("radio", name="2 To pain").click()
    page.get_by_role("radio", name="2 Sounds only").click()
    page.get_by_role("radio", name="4 Withdraws").click()
    page.get_by_role("radio", name="One unreactive").click()
    page.get_by_label("Systolic BP").fill("128")
    page.get_by_role("radio", name="No CT here").click()
    expect(page.locator(".pathway").first).to_have_text("Transfer now", timeout=8000)
    page.screenshot(path=f"{SHOTS}/02_new_case_preview.png", full_page=True)
    page.get_by_role("button", name="Save and get decision").click()
    page.wait_for_url("**/doctor/case/**")
    expect(page.get_by_role("button", name="Alert neurosurgeon (critical)")).to_be_visible()
    page.screenshot(path=f"{SHOTS}/03_case_before_alert.png", full_page=True)
    page.get_by_role("button", name="Alert neurosurgeon (critical)").click()
    expect(page.get_by_text("Waiting for 3 neurosurgeons")).to_be_visible(timeout=8000)
    page.screenshot(path=f"{SHOTS}/04_case_waiting.png", full_page=True)
    case_url = page.url

    neuro = ctx(b, mobile=True)
    login(neuro, "neuro1@demo.ror")
    neuro.locator(".row-link").first.click()
    neuro.wait_for_url("**/specialist/**")
    expect(neuro.get_by_role("button", name="Transfer")).to_be_visible()
    neuro.screenshot(path=f"{SHOTS}/05_specialist_card_mobile.png", full_page=True)
    neuro.get_by_role("button", name="Transfer").click()
    neuro.get_by_label("Destination").select_option(index=1)
    dest = neuro.get_by_label("Destination").evaluate("s => s.options[s.selectedIndex].text")
    neuro.get_by_label("Instructions for the duty doctor").fill(
        "Intubate if GCS falls further. Head up 30 degrees. Send with doctor.")
    neuro.get_by_role("button", name="Send decision").click()
    expect(neuro.locator(".decision .pathway")).to_contain_text("Transfer", timeout=8000)
    neuro.screenshot(path=f"{SHOTS}/06_specialist_decided_mobile.png", full_page=True)
    first_dest = dest

    # The surgeon changes their mind: send the patient to the other hub.
    neuro.get_by_role("button", name="Revise decision").click()
    neuro.get_by_label("Destination").select_option(index=2)
    dest = neuro.get_by_label("Destination").evaluate("s => s.options[s.selectedIndex].text")
    # No reason yet: the app must not allow sending.
    expect(neuro.get_by_role("button", name="Send revised decision")).to_be_disabled()
    neuro.get_by_label("Reason for the change (required)").fill("First hub theatre now busy")
    neuro.get_by_role("button", name="Send revised decision").click()
    expect(neuro.get_by_role("button", name="Revise decision")).to_be_visible(timeout=8000)
    neuro.screenshot(path=f"{SHOTS}/06b_specialist_revised_mobile.png", full_page=True)
    print("destination:", first_dest, "-> revised to", dest)

    # The first hospital sees the cancellation.
    old = ctx(b)
    login(old, "hub1@demo.ror" if "Chengalpattu" in first_dest else "hub2@demo.ror")
    old.goto(f"{URL}/hospital")
    old.locator(".row-link").first.click()
    expect(old.get_by_text("Transfer cancelled: the neurosurgeon changed")).to_be_visible(timeout=8000)

    desk = ctx(b)
    login(desk, "hub1@demo.ror" if "Chengalpattu" in dest else "hub2@demo.ror")
    desk.locator(".row-link").first.click()
    desk.wait_for_url("**/hospital/referrals/**")
    desk.screenshot(path=f"{SHOTS}/07_hospital_incoming.png", full_page=True)
    desk.get_by_role("button", name="Accept").click()
    expect(desk.get_by_text("Accepted. Waiting for the ambulance")).to_be_visible(timeout=8000)

    page.goto(case_url)
    page.get_by_role("button", name="Ambulance has left: mark dispatched").click(timeout=10000)
    expect(page.locator(".timeline")).to_contain_text("Ambulance dispatched", timeout=10000)

    # Hospital confirms arrival and handover; the doctor's dashboard follows.
    desk.reload()
    desk.get_by_role("button", name="Patient has arrived").click(timeout=10000)
    desk.get_by_role("button", name="Handover complete").click(timeout=10000)
    expect(desk.get_by_text("This referral is completed")).to_be_visible(timeout=8000)
    page.goto(f"{URL}/doctor")
    first = page.locator(".row-link").first
    expect(first).to_contain_text("Transferred", timeout=10000)
    expect(first).to_contain_text("handover complete")
    page.screenshot(path=f"{SHOTS}/08b_doctor_dashboard.png", full_page=True)
    page.goto(case_url)
    expect(page.get_by_text("Handover complete. This case is finished")).to_be_visible(timeout=8000)
    page.screenshot(path=f"{SHOTS}/08_case_timeline.png", full_page=True)

    coord = ctx(b)
    login(coord, "coordinator@demo.ror")
    coord.get_by_role("button", name="Run escalation check now").click()
    expect(coord.get_by_text("Timed out:")).to_be_visible()
    coord.screenshot(path=f"{SHOTS}/09_coordinator.png", full_page=True)

    # --- Safety net: a retained patient worsens on re-check ---
    page.goto(f"{URL}/doctor/new")
    page.get_by_label("Injury", exact=True).fill("Pedestrian, minor fall after bike brushed past")
    page.get_by_label("Age (years)").fill("30")
    page.get_by_label("Hours since injury").fill("1")
    page.get_by_label("Vomiting episodes").fill("0")
    for row in page.locator(".yesno").all():
        row.get_by_role("button", name="No").click()
    expect(page.locator(".pathway").first).to_have_text("Retain and observe", timeout=8000)
    page.get_by_role("button", name="Save and get decision").click()
    page.wait_for_url("**/doctor/case/**")
    expect(page.get_by_text("Watching this retained patient")).to_be_visible(timeout=8000)
    page.screenshot(path=f"{SHOTS}/11_safety_net_active.png", full_page=True)

    with page.expect_download() as dl:
        page.get_by_role("button", name="Download referral letter (PDF)").click()
    assert dl.value.suggested_filename.endswith(".pdf")

    page.get_by_role("link", name="Record re-check now").click()
    page.wait_for_url("**/reassess")
    expect(page.get_by_text("Previous GCS: 15")).to_be_visible(timeout=8000)
    page.get_by_role("radio", name="3 To voice").click()
    page.get_by_role("radio", name="4 Confused").click()
    page.get_by_role("radio", name="5 Localises pain").click()
    expect(page.locator(".pathway").first).to_have_text("Transfer now", timeout=8000)
    page.get_by_role("button", name="Save and get decision").click()
    page.wait_for_url(lambda u: u.endswith(u.split("/doctor/case/")[1]) and "reassess" not in u)
    expect(page.get_by_text("Patient worsened: case reopened automatically")).to_be_visible(timeout=8000)
    expect(page.get_by_text("Waiting for 3 neurosurgeons")).to_be_visible(timeout=8000)
    page.screenshot(path=f"{SHOTS}/12_safety_net_escalated.png", full_page=True)

    page.get_by_role("button", name="தமிழ்").click()
    page.goto(f"{URL}/doctor/new")
    page.screenshot(path=f"{SHOTS}/10_tamil_form.png")
    b.close()

print("console errors:", errors or "none")
sys.exit(1 if errors else 0)
