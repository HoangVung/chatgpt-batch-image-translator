# Hướng dẫn kiểm chứng Free-of-Charges-Books-Translator

Bắt đầu từ [đặc tả hệ thống](SYSTEM_SPEC.vi.md) để xác định hành vi cần giữ. Bảng dưới đây chỉ định tuyến kiểm thử; không mô tả chức năng thay cho đặc tả.

| Thay đổi | Nơi kiểm tra trước |
| --- | --- |
| Gemini, login, quota, dừng hoặc retry | `test_gemini_web.py`, `test_login*.py`, `test_quota*.py`, `test_worker_control.py`, `test_desktop_controller.py` |
| ChatGPT, upload, gửi, nhận ảnh | `test_single_submit.py`, `test_upload_attachment.py`, `test_response_detection.py`, `test_image_results.py`, `test_books34_*.py`, `test_regressions.py` |
| UI, bốn phiên, xung đột dữ liệu | `test_web_*.py`, `test_workflow_*.py`, `test_resource_guard.py`, `test_folder_progress*.py` |
| QC/dựng trang | `test_layout*.py` và các tiêu chuẩn trong [BOOK_LAYOUT.md](../BOOK_LAYOUT.md) |
| Bản đóng gói | `verify_packaged_workflows.py` và [RELEASE_CHECKLIST.md](../RELEASE_CHECKLIST.md) |

Các tên test ở trên nằm trong [tests/](../tests/). Chạy nhóm liên quan trước, rồi `python -m unittest discover -s tests -v` khi môi trường đủ dependency/Chromium. Test mô phỏng không thay thế kiểm tra web thật. Khi có quyền thử live, sử dụng bộ ảnh hợp lệ và thư mục thử riêng; kiểm chứng PNG/CSV, và nếu sửa auto-next thì phải thấy lô kế thực sự khởi động. Không dừng job đang chạy tốt để thử một thay đổi tài liệu.
