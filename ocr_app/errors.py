"""Các loại lỗi có thông báo thân thiện cho người dùng."""

from __future__ import annotations

import re


_ENGLISH_EXACT = {
    "OCR đã được hủy.": "OCR was cancelled.",
    "OCR đã tạm dừng. Tiến độ đã được lưu.": "OCR was paused. Progress was saved.",
    "Vui lòng chọn một file PDF.": "Choose a PDF file to continue.",
    "File PDF đã chọn không tồn tại hoặc không thể truy cập.": "The selected PDF does not exist or cannot be accessed.",
    "File đầu vào phải có định dạng .pdf.": "The source file must be a PDF.",
    "File PDF đang rỗng.": "The selected PDF is empty.",
    "Không thể khởi động thành phần xử lý PDF.": "The PDF processing component could not be started.",
    "Không thể đọc thông tin file PDF trong thời gian cho phép.": "The PDF information could not be read within the time limit.",
    "File PDF được bảo vệ bằng mật khẩu và không thể xử lý.": "Password-protected PDFs cannot be processed.",
    "Không thể đọc file PDF. File có thể bị hỏng hoặc không đúng định dạng.": "The PDF could not be read. It may be damaged or invalid.",
    "File PDF không có trang nào để xử lý.": "The PDF has no pages to process.",
    "Không đủ dung lượng trống để hoàn tất OCR.": "There is not enough free disk space to complete OCR.",
    "Windows từ chối quyền ghi file kết quả.": "Windows denied permission to write the output file.",
    "OCR không hoàn tất do lỗi hệ thống.": "OCR could not be completed because of a system error.",
    "Không thể hoàn tất file PDF.": "The output PDF could not be finalized.",
    "File PDF kết quả không hợp lệ.": "The output PDF is invalid.",
    "Không thể lưu file kết quả vào thư mục đã chọn.": "The output file could not be saved in the selected folder.",
    "Không thể truy cập thư mục dữ liệu OCR.": "The OCR data folder cannot be accessed.",
    "Không thể lưu tiến độ OCR.": "OCR progress could not be saved.",
    "Không thể đọc dữ liệu của tác vụ OCR.": "The OCR job data could not be read.",
    "File PDF nguồn đã thay đổi. Hãy tạo một tác vụ OCR mới.": "The source PDF has changed. Create a new OCR job.",
    "Không thể xóa dữ liệu của tác vụ OCR.": "The OCR job data could not be deleted.",
    "Không thể dọn dữ liệu OCR tạm.": "Temporary OCR data could not be cleaned up.",
    "Không thể lưu cài đặt.": "Settings could not be saved.",
    "Hãy chọn ít nhất một trang để OCR.": "Select at least one page to process.",
    "Phạm vi trang không hợp lệ. Ví dụ: 1-5, 8, 12-20.": "The page range is invalid. Example: 1-5, 8, 12-20.",
    "OCR không hoàn tất do lỗi không dự kiến.": "OCR could not be completed because of an unexpected error.",
    "Không thể mở thư mục kết quả.": "The output folder could not be opened.",
    "Không thể di chuyển dữ liệu OCR.": "The OCR data could not be moved.",
}


def _english_message(message: str) -> str:
    exact = _ENGLISH_EXACT.get(message)
    if exact:
        return exact

    match = re.fullmatch(r"File PDF có (\d+) trang.+", message)
    if match:
        total = match.group(1)
        return f"This PDF has {total} pages. Select pages from 1 to {total}."
    match = re.fullmatch(r'Không tìm thấy file PDF nguồn "(.+)"\.', message)
    if match:
        return f'The source PDF "{match.group(1)}" was not found.'
    match = re.search(r"trang (\d+)", message, flags=re.IGNORECASE)
    if match:
        return f"Page {match.group(1)} could not be processed."

    prefixes = (
        ("Không tìm thấy Tesseract OCR", "The OCR engine was not found."),
        ("Không tìm thấy Poppler", "The PDF processing component was not found."),
        (
            "Đã tìm thấy Poppler nhưng",
            "The PDF processing component could not be started.",
        ),
        (
            "Poppler không hoạt động đúng",
            "The PDF processing component is not working correctly.",
        ),
        ("Đã tìm thấy Tesseract nhưng", "The OCR engine could not be started."),
        ("Tesseract chưa có dữ liệu", "English OCR language data is missing."),
        ("Không thể ghi dữ liệu vào", "The selected folder is not writable."),
        ("Lớp text OCR", "Saved OCR progress is invalid and will be processed again."),
    )
    for prefix, translated in prefixes:
        if message.startswith(prefix):
            return translated
    return "OCR could not be completed. See the technical details for more information."


class AppError(Exception):
    """Lỗi dự kiến có thể hiển thị trực tiếp trên giao diện."""

    def __init__(self, user_message: str, technical_message: str | None = None) -> None:
        # str(exception) luôn an toàn để hiển thị; chi tiết kỹ thuật được log riêng.
        super().__init__(user_message)
        self.user_message = user_message
        self.technical_message = technical_message or user_message

    def localized(self, language: str) -> str:
        return (
            _english_message(self.user_message)
            if language == "en"
            else self.user_message
        )


class ValidationError(AppError):
    """Dữ liệu đầu vào không hợp lệ."""


class DependencyError(AppError):
    """Thiếu hoặc cấu hình sai công cụ bên ngoài."""


class ProcessingError(AppError):
    """PDF hoặc một trang không thể được xử lý."""


class UserCancelled(AppError):
    """Người dùng yêu cầu dừng tác vụ."""

    def __init__(self) -> None:
        super().__init__("OCR đã được hủy.")


class UserPaused(AppError):
    """Tác vụ đã dừng và giữ lại checkpoint để tiếp tục."""

    def __init__(self) -> None:
        super().__init__("OCR đã tạm dừng. Tiến độ đã được lưu.")
