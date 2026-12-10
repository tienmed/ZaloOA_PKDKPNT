/**
 * Google Apps Script — Tự động nhận danh sách khách quét QR Quan tâm & Chia sẻ SĐT Zalo OA
 * Cách dùng:
 * 1. Mở Google Sheet phòng khám → Tiện ích mở rộng (Extensions) → Apps Script.
 * 2. Xóa code mẫu, dán toàn bộ đoạn code này vào → bấm Lưu (Ctrl+S).
 * 3. Bấm Triển khai (Deploy) → Tùy chọn triển khai mới (New deployment) → Ứng dụng web (Web app):
 *    - Thực thi với tư cách: Tôi (Me)
 *    - Người có quyền truy cập: Bất kỳ ai (Anyone)
 * 4. Copy URL Web App (https://script.google.com/macros/s/.../exec) dán vào biến
 *    GOOGLE_SHEET_WEBHOOK_URL trên Vercel.
 */

const SHEET_NAME = "Khach_Zalo_OA";
// Tùy chọn: đặt chuỗi bí mật trùng với GOOGLE_SHEET_WEBHOOK_SECRET trên Vercel (để trống nếu không cần)
const SECRET_TOKEN = "";

function doPost(e) {
  try {
    const data = JSON.parse((e && e.postData && e.postData.contents) || "{}");
    if (SECRET_TOKEN && data.secret !== SECRET_TOKEN) {
      return ContentService.createTextOutput(JSON.stringify({ ok: false, error: "Unauthorized" }))
        .setMimeType(ContentService.MimeType.JSON);
    }

    const ss = SpreadsheetApp.getActiveSpreadsheet();
    let sheet = ss.getSheetByName(SHEET_NAME);
    if (!sheet) {
      sheet = ss.insertSheet(SHEET_NAME);
      sheet.appendRow([
        "Thời gian (VN)",
        "Sự kiện",
        "Tên Zalo",
        "SĐT Zalo",
        "Zalo User ID",
        "Mã BN HIS",
        "Trạng thái ghép",
        "Ghi chú"
      ]);
      sheet.getRange(1, 1, 1, 8).setFontWeight("bold").setBackground("#0f766e").setFontColor("#ffffff");
      sheet.setFrozenRows(1);
    }

    const rowValues = [
      data.timestamp_vn || Utilities.formatDate(new Date(), "Asia/Ho_Chi_Minh", "dd/MM/yyyy, HH:mm:ss"),
      data.event_type || "",
      data.display_name || "",
      data.phone ? "'" + String(data.phone) : "",
      data.zalo_user_id ? "'" + String(data.zalo_user_id) : "",
      data.patient_code || "",
      data.match_status || "",
      data.note || ""
    ];

    // Nếu đã có Zalo User ID trong bảng → cập nhật dòng cũ (điền thêm SĐT khi khách bấm Chia sẻ)
    const uid = String(data.zalo_user_id || "").trim();
    const lastRow = sheet.getLastRow();
    if (uid && lastRow >= 2) {
      const uidValues = sheet.getRange(2, 5, lastRow - 1, 1).getValues();
      for (let i = 0; i < uidValues.length; i++) {
        if (String(uidValues[i][0]).replace(/^'/, "").trim() === uid) {
          const targetRow = i + 2;
          // Giữ lại SĐT cũ nếu sự kiện mới chưa có SĐT
          const existingPhone = sheet.getRange(targetRow, 4).getValue();
          if (!rowValues[3] && existingPhone) {
            rowValues[3] = "'" + String(existingPhone).replace(/^'/, "");
          }
          sheet.getRange(targetRow, 1, 1, 8).setValues([rowValues]);
          return ContentService.createTextOutput(JSON.stringify({ ok: true, action: "updated", row: targetRow }))
            .setMimeType(ContentService.MimeType.JSON);
        }
      }
    }

    sheet.appendRow(rowValues);
    return ContentService.createTextOutput(JSON.stringify({ ok: true, action: "appended" }))
      .setMimeType(ContentService.MimeType.JSON);
  } catch (err) {
    return ContentService.createTextOutput(JSON.stringify({ ok: false, error: String(err) }))
      .setMimeType(ContentService.MimeType.JSON);
  }
}
