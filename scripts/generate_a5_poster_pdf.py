"""Generate a vibrant, print-ready A5 PDF poster (148mm x 210mm) for the clinic Zalo OA QR code."""

from __future__ import annotations

import base64
import html
import os
import shutil
import subprocess
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from app.config import settings
from app.database import SessionLocal
from app.services.qr_service import get_qr_follow_config, render_qr_bytes


def _find_chromium_browser() -> Path | None:
    """Locate Microsoft Edge or Google Chrome dynamically without hardcoded user paths."""
    candidates: list[Path] = []
    for env_key in ("PROGRAMFILES(X86)", "PROGRAMFILES", "LOCALAPPDATA"):
        root = os.environ.get(env_key, "").strip()
        if not root:
            continue
        r = Path(root)
        candidates.extend(
            [
                r / "Microsoft" / "Edge" / "Application" / "msedge.exe",
                r / "Google" / "Chrome" / "Application" / "chrome.exe",
            ]
        )
    for name in ("msedge", "chrome", "google-chrome", "chromium"):
        found = shutil.which(name)
        if found:
            candidates.append(Path(found))
    for path in candidates:
        if path.is_file():
            return path
    return None


def build_poster_html(cfg: dict[str, str], address: str = "461 Sư Vạn Hạnh, Phường Hòa Hưng, TP. Hồ Chí Minh") -> str:
    """Build vibrant, full-bleed A5 (148mm x 210mm) HTML poster with embedded vector SVG QR."""
    facility = html.escape(cfg.get("facility_name") or settings.zalo_facility_name)
    oa_name = html.escape(cfg.get("oa_name") or settings.zalo_oa_name)
    oa_id = html.escape(cfg.get("oa_id") or settings.zalo_oa_id)
    hotline = html.escape(cfg.get("hotline") or settings.zalo_hotline)
    zalo_url = html.escape(cfg.get("zalo_url") or f"https://zalo.me/{settings.zalo_oa_id}")
    headline = html.escape(cfg.get("qr_standee_headline") or "QUÉT MÃ QUAN TÂM ZALO OA PHÒNG KHÁM")
    subtext = html.escape(
        cfg.get("qr_standee_subtext")
        or "Nhận lịch hẹn khám, kết quả xét nghiệm & hỗ trợ CSKH miễn phí (0đ) ngay trên Zalo."
    )
    address_esc = html.escape(address)

    svg_bytes, _, _ = render_qr_bytes(settings.zalo_oa_id, fmt="svg", scale=10)
    qr_data_uri = f"data:image/svg+xml;base64,{base64.b64encode(svg_bytes).decode('ascii')}"

    return f"""<!DOCTYPE html>
<html lang="vi">
<head>
  <meta charset="UTF-8" />
  <title>Poster A5 QR Zalo OA — {facility}</title>
  <style>
    @page {{
      size: 148mm 210mm;
      margin: 0;
    }}
    * {{
      box-sizing: border-box;
      -webkit-print-color-adjust: exact !important;
      print-color-adjust: exact !important;
    }}
    html, body {{
      margin: 0;
      padding: 0;
      width: 148mm;
      height: 210mm;
      overflow: hidden;
      font-family: 'Segoe UI', 'Roboto', Arial, sans-serif;
      background: #0b4f8c;
      color: #0f172a;
    }}

    .poster {{
      position: relative;
      width: 148mm;
      height: 210mm;
      background: linear-gradient(155deg, #0068ff 0%, #0284c7 34%, #0d9488 72%, #0f766e 100%);
      padding: 7mm 8mm 6mm;
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      overflow: hidden;
    }}

    /* Vibrant decorative background shapes */
    .blob-1 {{
      position: absolute;
      top: -22mm;
      right: -18mm;
      width: 68mm;
      height: 68mm;
      border-radius: 50%;
      background: radial-gradient(circle, rgba(250, 204, 21, 0.34) 0%, rgba(250, 204, 21, 0) 70%);
      pointer-events: none;
    }}
    .blob-2 {{
      position: absolute;
      bottom: 24mm;
      left: -24mm;
      width: 74mm;
      height: 74mm;
      border-radius: 50%;
      background: radial-gradient(circle, rgba(56, 189, 248, 0.32) 0%, rgba(56, 189, 248, 0) 70%);
      pointer-events: none;
    }}
    .blob-3 {{
      position: absolute;
      top: 56mm;
      right: -16mm;
      width: 48mm;
      height: 48mm;
      border-radius: 50%;
      background: radial-gradient(circle, rgba(244, 114, 182, 0.22) 0%, rgba(244, 114, 182, 0) 70%);
      pointer-events: none;
    }}
    .dot-grid {{
      position: absolute;
      top: 10mm;
      left: 7mm;
      width: 24mm;
      height: 16mm;
      background-image: radial-gradient(rgba(255, 255, 255, 0.28) 1.2px, transparent 1.2px);
      background-size: 4mm 4mm;
      pointer-events: none;
    }}

    /* Header */
    .header {{
      position: relative;
      z-index: 2;
      text-align: center;
      color: #ffffff;
    }}
    .top-badges {{
      display: flex;
      justify-content: center;
      align-items: center;
      gap: 2.5mm;
      margin-bottom: 3mm;
    }}
    .facility-pill {{
      display: inline-flex;
      align-items: center;
      gap: 1.5mm;
      background: rgba(255, 255, 255, 0.18);
      border: 1px solid rgba(255, 255, 255, 0.42);
      color: #ffffff;
      font-size: 8.5pt;
      font-weight: 700;
      padding: 1.4mm 4mm;
      border-radius: 999px;
      letter-spacing: 0.02em;
    }}
    .promo-ribbon {{
      display: inline-flex;
      align-items: center;
      background: linear-gradient(90deg, #f59e0b 0%, #f97316 100%);
      color: #ffffff;
      font-size: 8pt;
      font-weight: 800;
      padding: 1.4mm 3.6mm;
      border-radius: 999px;
      letter-spacing: 0.03em;
      box-shadow: 0 2px 8px rgba(249, 115, 22, 0.45);
    }}
    .headline {{
      margin: 0 0 1.8mm;
      font-size: 16.5pt;
      font-weight: 900;
      line-height: 1.18;
      letter-spacing: -0.01em;
      text-transform: uppercase;
      text-shadow: 0 2px 8px rgba(15, 23, 42, 0.26);
    }}
    .subtext {{
      margin: 0 auto;
      max-width: 122mm;
      font-size: 8.8pt;
      line-height: 1.35;
      color: rgba(255, 255, 255, 0.94);
      font-weight: 500;
    }}

    /* Main white centerpiece card */
    .main-card {{
      position: relative;
      z-index: 2;
      background: #ffffff;
      border-radius: 6mm;
      padding: 4.8mm 5.5mm 4.6mm;
      box-shadow: 0 10px 26px rgba(15, 23, 42, 0.24);
      display: flex;
      flex-direction: column;
      align-items: center;
      gap: 3.4mm;
    }}

    .scan-cta {{
      display: inline-flex;
      align-items: center;
      gap: 1.8mm;
      background: linear-gradient(90deg, #0068ff 0%, #0ea5e9 100%);
      color: #ffffff;
      font-size: 8.8pt;
      font-weight: 800;
      padding: 1.6mm 5mm;
      border-radius: 999px;
      letter-spacing: 0.03em;
      text-transform: uppercase;
      box-shadow: 0 3px 10px rgba(0, 104, 255, 0.28);
    }}

    /* Scanner frame around QR */
    .qr-scanner-wrap {{
      position: relative;
      padding: 3.2mm;
      background: #ffffff;
      border-radius: 4.5mm;
      border: 1.5px solid #e2e8f0;
      box-shadow: 0 4px 14px rgba(15, 23, 42, 0.08);
    }}
    .corner {{
      position: absolute;
      width: 6.5mm;
      height: 6.5mm;
      border-color: #0068ff;
      border-style: solid;
    }}
    .c-tl {{ top: -1.5px; left: -1.5px; border-width: 3px 0 0 3px; border-top-left-radius: 4.5mm; border-color: #0068ff; }}
    .c-tr {{ top: -1.5px; right: -1.5px; border-width: 3px 3px 0 0; border-top-right-radius: 4.5mm; border-color: #0d9488; }}
    .c-bl {{ bottom: -1.5px; left: -1.5px; border-width: 0 0 3px 3px; border-bottom-left-radius: 4.5mm; border-color: #f97316; }}
    .c-br {{ bottom: -1.5px; right: -1.5px; border-width: 0 3px 3px 0; border-bottom-right-radius: 4.5mm; border-color: #0068ff; }}

    .qr-img {{
      display: block;
      width: 56mm;
      height: 56mm;
    }}

    .oa-link-pill {{
      font-family: Consolas, 'Courier New', monospace;
      font-size: 8.5pt;
      font-weight: 700;
      color: #0369a1;
      background: #f0f9ff;
      border: 1px solid #bae6fd;
      padding: 1mm 3.8mm;
      border-radius: 999px;
    }}

    /* 3 vibrant benefit chips */
    .benefits-row {{
      width: 100%;
      display: grid;
      grid-template-columns: repeat(3, 1fr);
      gap: 2.2mm;
    }}
    .benefit-chip {{
      border-radius: 3mm;
      padding: 2.2mm 2mm;
      text-align: center;
      font-size: 7.8pt;
      font-weight: 700;
      line-height: 1.25;
    }}
    .b-blue {{
      background: #eff6ff;
      border: 1px solid #bfdbfe;
      color: #1d4ed8;
    }}
    .b-teal {{
      background: #f0fdfa;
      border: 1px solid #99f6e4;
      color: #0f766e;
    }}
    .b-amber {{
      background: #fffbeb;
      border: 1px solid #fde68a;
      color: #b45309;
    }}
    .benefit-icon {{
      display: block;
      font-size: 12pt;
      margin-bottom: 0.6mm;
    }}

    /* 2-Step guide */
    .steps-box {{
      width: 100%;
      background: linear-gradient(135deg, #f8fafc 0%, #f0fdfa 100%);
      border: 1.2px solid #cbd5e1;
      border-radius: 3.8mm;
      padding: 3mm 3.6mm;
      display: flex;
      flex-direction: column;
      gap: 2.2mm;
    }}
    .steps-title {{
      font-size: 8.2pt;
      font-weight: 800;
      text-transform: uppercase;
      letter-spacing: 0.03em;
      color: #0f766e;
      margin: 0;
    }}
    .step-item {{
      display: flex;
      align-items: center;
      gap: 2.6mm;
      font-size: 8.6pt;
      line-height: 1.32;
      color: #0f172a;
    }}
    .step-num {{
      width: 6.2mm;
      height: 6.2mm;
      border-radius: 50%;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      font-size: 9pt;
      font-weight: 900;
      color: #ffffff;
      flex-shrink: 0;
    }}
    .s1 {{
      background: linear-gradient(135deg, #0068ff 0%, #0284c7 100%);
      box-shadow: 0 2px 6px rgba(0, 104, 255, 0.35);
    }}
    .s2 {{
      background: linear-gradient(135deg, #f97316 0%, #ea580c 100%);
      box-shadow: 0 2px 6px rgba(249, 115, 22, 0.35);
    }}
    .highlight-tag {{
      background: #fef3c7;
      color: #9a3412;
      font-weight: 800;
      padding: 0.3mm 1.5mm;
      border-radius: 1.2mm;
    }}

    /* Footer */
    .footer {{
      position: relative;
      z-index: 2;
      display: flex;
      justify-content: space-between;
      align-items: center;
      padding: 2.6mm 4mm;
      background: rgba(15, 23, 42, 0.24);
      border: 1px solid rgba(255, 255, 255, 0.24);
      border-radius: 3.5mm;
      color: #ffffff;
      font-size: 8.4pt;
    }}
    .footer-hotline {{
      display: flex;
      align-items: center;
      gap: 1.6mm;
      font-weight: 700;
    }}
    .hotline-num {{
      color: #fde047;
      font-size: 10pt;
      font-weight: 900;
      letter-spacing: 0.02em;
    }}
    .footer-oa {{
      text-align: right;
      font-size: 7.8pt;
      color: rgba(255, 255, 255, 0.9);
    }}
    .footer-oa strong {{
      display: block;
      font-size: 8.3pt;
      color: #ffffff;
    }}
  </style>
</head>
<body>
  <div class="poster">
    <div class="blob-1"></div>
    <div class="blob-2"></div>
    <div class="blob-3"></div>
    <div class="dot-grid"></div>

    <header class="header">
      <div class="top-badges">
        <span class="facility-pill">✚ {facility}</span>
        <span class="promo-ribbon">★ MIỄN PHÍ 100% • CHỈ 2 CHẠM</span>
      </div>
      <h1 class="headline">{headline}</h1>
      <p class="subtext">{subtext}</p>
    </header>

    <main class="main-card">
      <div class="scan-cta">📱 MỞ ZALO QUÉT MÃ NGAY TẠI ĐÂY</div>

      <div class="qr-scanner-wrap">
        <span class="corner c-tl"></span>
        <span class="corner c-tr"></span>
        <span class="corner c-bl"></span>
        <span class="corner c-br"></span>
        <img class="qr-img" src="{qr_data_uri}" alt="Mã QR Zalo OA {oa_id}" />
      </div>

      <div class="oa-link-pill">{zalo_url}</div>

      <div class="benefits-row">
        <div class="benefit-chip b-blue">
          <span class="benefit-icon">📅</span>
          Nhắc lịch tái khám<br />tự động
        </div>
        <div class="benefit-chip b-teal">
          <span class="benefit-icon">🧪</span>
          Nhận kết quả khám<br />nhanh chóng
        </div>
        <div class="benefit-chip b-amber">
          <span class="benefit-icon">💬</span>
          Hỏi đáp CSKH<br />miễn phí 0đ
        </div>
      </div>

      <div class="steps-box">
        <p class="steps-title">Hướng dẫn nhanh cho Quý khách (chưa tới 5 giây)</p>
        <div class="step-item">
          <span class="step-num s1">1</span>
          <div>Mở ứng dụng <strong>Zalo</strong>, quét mã QR ở trên và bấm <strong>Quan tâm</strong>.</div>
        </div>
        <div class="step-item">
          <span class="step-num s2">2</span>
          <div>Bấm <strong>Chia sẻ</strong> trên thẻ thông tin để xác nhận <span class="highlight-tag">SĐT Zalo có sẵn</span> (không cần gõ tay).</div>
        </div>
      </div>
    </main>

    <footer class="footer">
      <div class="footer-hotline">
        <div>
          <div>📞 Hotline: <span class="hotline-num">{hotline}</span></div>
          <div style="font-size:7.3pt;font-weight:500;color:rgba(255,255,255,0.9);margin-top:0.5mm;">📍 {address_esc}</div>
        </div>
      </div>
      <div class="footer-oa">
        <strong>{oa_name}</strong>
        <span>Zalo OA ID: {oa_id}</span>
      </div>
    </footer>
  </div>
</body>
</html>
"""


def generate_a5_poster_pdf(output_pdf: Path | None = None) -> Path:
    """Render HTML poster and convert to print-ready A5 PDF via headless Edge/Chrome."""
    docs_dir = BASE_DIR / "docs"
    docs_dir.mkdir(parents=True, exist_ok=True)
    pdf_path = output_pdf or (docs_dir / "Poster_QR_Zalo_OA_A5.pdf")
    html_path = docs_dir / "Poster_QR_Zalo_OA_A5.html"

    with SessionLocal() as db:
        cfg = get_qr_follow_config(db)

    html_content = build_poster_html(cfg)
    html_path.write_text(html_content, encoding="utf-8")

    browser = _find_chromium_browser()
    if browser is None:
        raise RuntimeError("Không tìm thấy Microsoft Edge hoặc Google Chrome để xuất PDF.")

    cmd = [
        str(browser),
        "--headless=new",
        "--disable-gpu",
        "--no-first-run",
        "--no-default-browser-check",
        "--no-pdf-header-footer",
        "--print-to-pdf-no-header",
        f"--print-to-pdf={pdf_path.resolve()}",
        html_path.resolve().as_uri(),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    if proc.returncode != 0 or not pdf_path.is_file():
        raise RuntimeError(f"Xuất PDF thất bại (code={proc.returncode}): {proc.stderr or proc.stdout}")

    return pdf_path


if __name__ == "__main__":
    out = generate_a5_poster_pdf()
    print(f"PDF_CREATED={out}")
    print(f"SIZE_BYTES={out.stat().st_size}")
