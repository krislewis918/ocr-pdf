# OCR PDF 1.2

[![CI](https://github.com/krislewis918/ocr-pdf/actions/workflows/ci.yml/badge.svg)](https://github.com/krislewis918/ocr-pdf/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/krislewis918/ocr-pdf)](https://github.com/krislewis918/ocr-pdf/releases/latest)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

[English](README.en.md) · [Đóng góp](CONTRIBUTING.md) · [Bảo mật](SECURITY.md) · [MIT License](LICENSE)

Ứng dụng desktop Windows biến PDF scan thành Searchable PDF. Bản kết quả giữ nguyên lớp hình ảnh đã nén của PDF nguồn và chỉ thêm lớp chữ OCR, vì vậy không còn rasterize toàn bộ tài liệu vào PDF mới.

- Xử lý hoàn toàn trên máy; app không tải tài liệu hoặc kết quả lên Internet.
- Hỗ trợ Tiếng Anh, Tiếng Việt và tài liệu song ngữ.
- Tạm dừng, đóng app và tiếp tục theo checkpoint từng trang.
- Giữ ảnh nguồn để tránh làm PDF kết quả phình dung lượng.

## Tải và cài đặt

Tải `OCR-PDF-Setup-1.2.0.exe` và `SHA256SUMS.txt` từ [GitHub Releases](https://github.com/krislewis918/ocr-pdf/releases/latest), kiểm tra SHA-256 nếu cần rồi chạy installer.

Installer cho phép chọn thư mục cài trên PC và ghi nhớ vị trí đó khi nâng cấp. Bộ cài đã chứa Python runtime, engine OCR/PDF và dữ liệu English/Vietnamese; máy đích không cần cài Python, language pack hay sửa `PATH`.

Ứng dụng chưa ký số nên Windows có thể hiện SmartScreen. Nếu file được build từ source này, chọn **More info** rồi **Run anyway**. Có thể gỡ ứng dụng trong **Installed apps** của Windows. Khi uninstall, app hỏi có xóa cài đặt, log, dữ liệu tạm và tiến độ đã lưu hay không; PDF nguồn và PDF kết quả không bị xóa.

## Thiết lập lần đầu

1. Chọn Tiếng Việt hoặc English.
2. Chọn **Thư mục dữ liệu OCR**. Checkpoint, lớp chữ tạm và log được lưu tại đây; nên chọn ổ còn nhiều dung lượng thay vì ổ hệ thống.
3. Settings chỉ lưu một file JSON rất nhỏ trong `%LOCALAPPDATA%\OCRPDFApp` để app nhớ ngôn ngữ và vị trí thư mục dữ liệu.

## Cách sử dụng

1. Chọn **File PDF nguồn**.
2. Chọn **Tiếng Anh**, **Tiếng Việt** hoặc **Tiếng Anh + Tiếng Việt** theo nội dung tài liệu.
3. Chọn tất cả trang hoặc nhập phạm vi như `1-5, 8, 12-20`.
4. Chọn thư mục kết quả. Lần đầu mặc định là thư mục file nguồn; app nhớ thư mục tùy chọn gần nhất.
5. Chọn **Bắt đầu OCR** và theo dõi số trang cùng thời gian còn lại.
6. Khi hoàn tất, chọn **Mở thư mục kết quả**.

Tên kết quả giữ dạng:

```text
document_searchable.pdf
document_searchable_2.pdf
```

App không ghi đè file đã có.

## Tạm dừng, tiếp tục và nhiều tác vụ

- **Tạm dừng OCR** dừng tiến trình đang chạy và giữ checkpoint từng trang.
- Khi đóng app lúc OCR đang chạy, chọn **Tạm dừng và thoát**. Mở lại app rồi chọn tác vụ để tiếp tục.
- Có thể tạo nhiều tác vụ. Mỗi thời điểm chỉ một tác vụ chạy; tác vụ khác có thể vào hàng chờ hoặc giữ trạng thái tạm dừng.
- **Hủy OCR** xóa checkpoint của tác vụ nhưng không ảnh hưởng PDF nguồn.
- Job đang chạy khi Windows/app bị tắt ngoài ý muốn sẽ xuất hiện lại với trạng thái **Bị gián đoạn**.
- App ngăn Windows sleep trong lúc OCR đang chạy nếu tùy chọn này được bật.
- Mỗi trang lỗi tạm thời được thử lại một lần; checkpoint các trang trước vẫn được giữ.

## Chất lượng OCR

- Hỗ trợ `eng`, `vie` và `eng+vie`; lựa chọn được lưu riêng trong từng tác vụ để resume không đổi cấu hình.
- Tự nhận biết trang bị xoay 90/180/270 độ và xoay trang kết quả về đúng chiều mà không nén lại ảnh nguồn.
- Tự hiệu chỉnh trang hơi nghiêng và tăng tương phản nhẹ cho scan mờ trên ảnh làm việc OCR.
- Hình ảnh gốc không bị deskew hoặc enhancement; lớp chữ được biến đổi ngược về đúng tọa độ hình gốc.
- Tài liệu dở dang từ bản 1.1.x tiếp tục bằng pipeline cũ (`eng`) để không trộn checkpoint khác thuật toán.

## Dung lượng PDF

OCR vẫn render từng trang ở 300 DPI để nhận diện chữ, nhưng ảnh render chỉ là dữ liệu tạm. PDF kết quả tái sử dụng nội dung trang nguồn và thêm lớp text-only. Bài test đầy đủ với tài liệu 245 trang cho kết quả 40,4 MB từ file nguồn 33,7 MB, thay vì 1,09 GB của pipeline cũ. Dung lượng thực tế tùy cấu trúc PDF nguồn và lượng chữ.

## Hướng dẫn và PDF mẫu

Màn hình **Hướng dẫn** trong app có hướng dẫn ngắn và nút mở `OCR-PDF-Sample.pdf`. Đây là PDF ảnh 2 trang; sau OCR có thể tìm `SAMPLE-2026` để kiểm tra lớp chữ.

Trong **Cài đặt**, app hiển thị dung lượng dữ liệu và phần có thể dọn. **Dọn dữ liệu** chỉ xóa file tạm không cần thiết, không xóa checkpoint đang tạm dừng. Hộp lỗi có nút **Sao chép chi tiết** để gửi thông tin chẩn đoán.

## Chạy từ source

Yêu cầu Windows và Python 3.11+:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\scripts\fetch_windows_tools.ps1
.\.venv\Scripts\python.exe app.py
```

Kiểm tra engine:

```powershell
.\.venv\Scripts\python.exe app.py --check-dependencies
```

Nếu không dùng thư mục portable `tools`, app cũng có thể tìm Tesseract/Poppler trong `PATH`, `TESSERACT_CMD` và `POPPLER_PATH`.

Thư mục `tools` không được lưu trong Git. Script `fetch_windows_tools.ps1` tải các bản engine đã xác định và chuẩn bị đúng cấu trúc cho development/build.

## Kiểm thử

```powershell
.\.venv\Scripts\python.exe -m ruff check app.py ocr_app tests scripts\create_sample_pdf.py
.\.venv\Scripts\python.exe -m pytest -q
```

## Build EXE và installer

```powershell
.\scripts\build_installer.ps1
```

Artifact được tạo tại `release\OCR-PDF-Setup-1.2.0.exe`; SHA-256 nằm trong `release\SHA256SUMS.txt`. PyInstaller dùng `onedir`, sau đó Inno Setup đóng gói thành một installer. Trang chọn thư mục cài luôn được hiển thị.

## Giới hạn hiện tại

- Chỉ xuất Searchable PDF; DOCX đã được loại bỏ vì khó giữ bố cục scan.
- Chỉ một job chạy cùng lúc để tránh tranh CPU/RAM và làm checkpoint dễ kiểm soát.
- EXE/installer chưa được ký số.

## Quyền riêng tư và bảo mật

OCR PDF không có telemetry và không gửi nội dung PDF ra ngoài. Checkpoint, log và kết quả nằm trong các thư mục do người dùng chọn. Khi gửi bug report, hãy xóa thông tin cá nhân khỏi ảnh chụp và log. Xem [SECURITY.md](SECURITY.md) để báo cáo lỗ hổng.

## Giấy phép

Source code của OCR PDF được phát hành theo [MIT License](LICENSE). Tesseract, Poppler, trained data và các thư viện đóng gói giữ giấy phép riêng của từng dự án; xem [THIRD-PARTY-NOTICES.txt](THIRD-PARTY-NOTICES.txt).
