# Lịch sử phiên bản

## 1.2.0 — 2026-07-14

- Thêm OCR Tiếng Anh, Tiếng Việt và tài liệu song ngữ; đóng gói sẵn model `eng`, `vie`, `osd` ưu tiên độ chính xác.
- Thêm tự nhận biết chiều trang, deskew scan nghiêng và tăng tương phản nhẹ cho scan mờ mà vẫn giữ nguyên ảnh nguồn.
- Lưu pipeline/ngôn ngữ và biến đổi từng trang trong checkpoint; job từ 1.1.x tiếp tục an toàn bằng pipeline cũ.
- Thử lại một lần khi một trang lỗi tạm thời, tăng kiểm tra cấu trúc/metadata của PDF trước khi công bố kết quả.
- Đồng bộ số trang giữa trạng thái chính và danh sách tác vụ; thêm cột ngôn ngữ.
- Thêm dung lượng có thể dọn và nút dọn dữ liệu không xóa checkpoint đang tạm dừng.
- Thêm hộp lỗi có nút sao chép chẩn đoán và cập nhật Hướng dẫn Tiếng Việt/English.
- Uninstaller cho phép chọn xóa cài đặt, log, file tạm và tiến độ; không xóa PDF nguồn hoặc PDF kết quả.

## 1.1.2 — 2026-07-14

- Sửa lớp chữ OCR bị lệch trên PDF có `MediaBox` hoặc `CropBox` bắt đầu ở tọa độ khác `(0, 0)`.
- Chuẩn hóa phép biến đổi theo cả điểm gốc và kích thước trang; giữ nguyên ảnh nguồn, dung lượng compact và checkpoint cũ.
- Bổ sung kiểm thử alignment cho tọa độ âm, CropBox riêng và trang xoay 90/180/270 độ.

## 1.1.1 — 2026-07-14

- Sửa màn hình thiết lập lần đầu bị ẩn khi cửa sổ root chưa hiển thị.

## 1.1.0 — 2026-07-14

- Giữ nguyên lớp hình ảnh đã nén của PDF nguồn và chỉ ghép lớp chữ OCR; bài test 245 trang giảm đầu ra từ 1,09 GB xuống 40,4 MB.
- Chỉ xuất Searchable PDF; loại bỏ DOCX.
- Thêm phạm vi trang tùy chọn và thư mục kết quả riêng.
- Thêm thư mục dữ liệu OCR do người dùng chọn, checkpoint theo trang và phục hồi sau khi app/Windows bị tắt.
- Thêm tạm dừng, tiếp tục, hủy tiến trình hiện tại, hàng chờ và danh sách nhiều tác vụ.
- Thêm ETA, ngăn sleep khi đang OCR và dọn dữ liệu tạm sau khi hoàn tất.
- Thêm giao diện Tiếng Việt/English, Settings, Hướng dẫn trong app và PDF mẫu.
- Giữ tên kết quả `_searchable.pdf`, tự thêm `_2`, `_3` và không ghi đè file đã có.
- Bổ sung bảo vệ tình huống app tắt đúng lúc vừa publish kết quả hoặc vừa ghi xong checkpoint trang.

## 1.0.1 — 2026-07-14

- Ngăn cửa sổ console của `pdfinfo`, `pdftoppm` và Tesseract nhấp nháy khi chuyển trang trên Windows.
- Xác nhận mỗi trang chỉ chạy một lượt Tesseract khi đồng thời xuất DOCX và Searchable PDF.
- Xác nhận nút **Hủy** dừng an toàn và không giữ file kết quả chưa hoàn chỉnh.
- Bổ sung test hồi quy cho cờ `CREATE_NO_WINDOW` và `SW_HIDE`.

## 1.0.0 — 2026-07-14

- Phát hành đầu tiên với DOCX, Searchable PDF, OCR `eng` ở 300 DPI và bộ cài Windows all-in-one.
