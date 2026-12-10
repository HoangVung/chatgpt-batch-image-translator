# Đặc tả hệ thống Batch Image Translator

Tài liệu chuẩn để người bảo trì và tác nhân AI xác định phạm vi, lần theo code và kiểm chứng thay đổi. Mốc đối chiếu: `main` tại `c676713` và các khác biệt được ghi riêng ở cuối. Khi làm việc trên nhánh khác, kiểm tra SHA và trạng thái checkout trước; kế hoạch, README, bản đóng gói và bản đang chạy có thể không cùng phiên bản.

## 1. Mục đích và giới hạn

Ứng dụng desktop xử lý ảnh sách theo từng lô: ảnh nguồn → chép nguyên văn → dịch → yêu cầu tạo ảnh với bản dịch → tải và xác thực PNG → ghi tiến trình. Ba lượt dùng cùng cuộc chat cho một ảnh; ảnh kế tiếp bắt đầu chat khác. ChatGPT và Gemini ở đây là **giao diện web**, không phải API. Thành công vận hành nghĩa là đã lưu đúng ảnh xuống đĩa; không chứng minh bản dịch, công thức, bố cục hay liên kết ảnh–phản hồi đã được hậu kiểm.

## 2. Bản đồ mã nguồn

| Thành phần | Tệp chính | Trách nhiệm |
| --- | --- | --- |
| Điểm khởi chạy | [app.pyw](../app.pyw), [desktop/webview_app.py](../desktop/webview_app.py) | Desktop pywebview mặc định; Tk là dự phòng. Điểm vào source cũng điều phối khởi chạy worker. |
| Giao diện và bridge | [ui/](../ui/), [desktop/web_api.py](../desktop/web_api.py), [desktop/web_scheduler.py](../desktop/web_scheduler.py) | Chọn sách, dịch vụ, tài khoản, thư mục; chạy/dừng/tiếp tục/retry; điều phối callback và hiển thị log theo sách. |
| Phiên và tài nguyên | [desktop/workflow_sessions.py](../desktop/workflow_sessions.py), [desktop/runtime.py](../desktop/runtime.py), [resource_guard.py](../resource_guard.py), [browser_profiles.py](../browser_profiles.py) | Cấu hình và bản chụp cấu hình khi khởi chạy; định tuyến worker; profile, lease và chống xung đột thư mục. |
| Điều phối lô | [desktop_controller.py](../desktop_controller.py), [worker_control.py](../worker_control.py) | Vòng đời tiến trình, kết quả worker, can thiệp thủ công, tính lượt kế tiếp và yêu cầu dừng. |
| Worker và provider | [run_chatgpt_batch.py](../run_chatgpt_batch.py), [run_chatgpt_batch_books34.py](../run_chatgpt_batch_books34.py), [books34_composer.py](../books34_composer.py), [gemini_web.py](../gemini_web.py) | Worker chuẩn và worker ChatGPT riêng cho Sách 3/4; Gemini được gọi từ worker chuẩn. Hai luồng ChatGPT có code riêng: khi sửa hành vi dùng chung, kiểm cả hai. |
| Trạng thái và tải ảnh | [progress_utils.py](../progress_utils.py), [png_attachments.py](../png_attachments.py), [response_reader.py](../response_reader.py), [image_quota.py](../image_quota.py) | Tiện ích tiến trình, nhận diện/tải ảnh, đọc phản hồi và hạn mức. Cách sử dụng từng tiện ích phụ thuộc worker; lần theo import thay vì suy từ tên tệp. |
| Hậu kiểm và dựng trang | [BOOK_LAYOUT.md](../BOOK_LAYOUT.md), [layout_pipeline.py](../layout_pipeline.py), [translation_evidence.py](../translation_evidence.py), các tệp `layout_*.py` | QC, bằng chứng, tái dựng và thí nghiệm offline. Không dùng kết quả thử nghiệm để tự động xác nhận bản dịch hoặc phát hành trang. |
| Đóng gói và vận hành | [PORTABLE_README.md](../PORTABLE_README.md), [RELEASE_CHECKLIST.md](../RELEASE_CHECKLIST.md), [SECURITY.md](../SECURITY.md) | Bản portable Windows/macOS khác với chạy từ source. Không build hay phát hành chỉ để thử sửa lỗi source. |

## 3. Cấu hình, dữ liệu và bất biến

- Chế độ worker: `main` (ảnh chờ), `retry` (ảnh lỗi), `force` (một ảnh chỉ định), `login` (chuẩn bị phiên). `desktop/runtime.py::build_process_launch` chuyển `RUN_MODE`, `SERVICE`, `START_FROM`, `BATCH_SIZE` và đường dẫn snapshot `BATCH_TRANSLATOR_SETTINGS_FILE`; bản đóng gói dùng `--worker`. Layout snapshot chỉ được truyền cho ChatGPT khi bật tùy chọn, không chạy trong `login`.
- Pywebview có bốn sách, hoạt động song song và tách trạng thái. Tk dự phòng không tương đương bốn phiên song song. Sách 1 dùng `app_settings.json`; Sách 2–4 dùng `workflows/book-{2,3,4}/app_settings.json` trong thư mục dữ liệu app. Đọc defaults trong `app.pyw`, đường dẫn/launch snapshot trong `desktop/runtime.py`, không lấy dữ liệu cá nhân làm mặc định.
- Tách nguồn, output và profile; không cho các workflow dùng output trùng/lồng nhau hoặc dùng chung profile. Xác nhận output cũ phải đúng với nguồn; `workflow_output.json` lưu định danh nguồn. Lease cục bộ không loại trừ chạy trùng trên hai máy qua thư mục đồng bộ. Không sao chép profile đang mở.
- Nguồn có tên `<số_trang>_<số_thứ_tự>.<jpg|jpeg|png|webp>`; kết quả `{số_trang:05d}_{số_thứ_tự:05d}VN.png`. Tên cũ chỉ nhận diện được nếu không mơ hồ. Không suy số trang in từ chỉ số xử lý hay tên file. Bước chạy lại một ảnh phải xác định đúng tên; giữ kết quả cũ đến khi có bản thay thế hợp lệ.
- `progress.csv` lưu lịch sử kết quả; `job_checkpoint.json` cho biết trạng thái lần chạy gần nhất. Không coi `done` là đủ nếu PNG thiếu/hỏng, hoặc checkpoint `running` là bằng chứng tiến trình còn sống. Đọc [JOB_COMPLETION.md](../JOB_COMPLETION.md) cho logic chọn ảnh, retry, tự chạy lượt tiếp và hoàn tất.
- Không đưa profile, cookie, thông tin đăng nhập, cấu hình cá nhân, dữ liệu/ảnh sách, log thật hoặc thư mục build lên repo. Repo công khai; fixture phải là dữ liệu được phép chia sẻ.

## 4. Hợp đồng giữa desktop và worker

1. UI chọn cấu hình sách; controller khởi chạy đúng worker với snapshot và kiểm tra tài nguyên. Worker dựng phạm vi từ nguồn, điểm bắt đầu, chế độ chạy và kết quả hợp lệ đã có.
2. Worker xác nhận login và trạng thái ô nhập, gắn ảnh, xác nhận lượt gửi, chờ phản hồi mới gắn với đúng lượt. Không suy thành công từ việc đã bấm Send; nếu không rõ lượt đã vào chat, không gửi lại mù quáng.
3. Sau lượt tạo ảnh, kiểm tra dữ liệu tải, lưu PNG rồi mới ghi `done`. Báo kết quả cho controller. Controller phân biệt **lô xong** với **job xong**, ảnh còn chờ với ảnh lỗi, và chặn tự chạy tiếp khi bị dừng hoặc cần thao tác.
4. Các mã kết thúc chính: `0` bình thường (chỉ `job.state=complete` mới là xong toàn bộ), `1` lỗi vận hành, `2` có ảnh lỗi, `3` không tiến triển, `4` chờ hạn mức ChatGPT, `5` Gemini tạm dừng. Không biến lỗi đăng nhập/hạn mức thành ảnh lỗi rồi retry vô hạn.

### Khác biệt giữa provider

- **ChatGPT:** kiểm tra trạng thái login, upload một ảnh, xác nhận gửi và ảnh mới; tách báo hạn mức tạo ảnh khỏi cảnh báo hoạt động bất thường. Khi đụng code dùng chung, kiểm tra worker chuẩn lẫn worker Sách 3/4.
- **Gemini:** kiểm tra phiên/profile, nhận diện lượt mới, khôi phục đúng chat một lần khi có URL và bằng chứng phù hợp; tạm dừng nếu vẫn không xác nhận được. Cấu hình nhiều profile có cơ chế riêng; không tự chuyển sang ChatGPT. Đối với hỗ trợ trực tiếp, không đổi tài khoản/hạn mức để làm cho lô chạy bằng mọi giá.
- **Sự cố thực tế:** xem [Batch Image Recovery](../.agents/skills/batch-image-recovery/SKILL.md). Mốc ~60 giây kích hoạt kiểm tra log và hai cửa sổ app/Chrome, không tự kết luận treo. Lượt đã xác nhận nhưng biến mất phải giữ ảnh chưa hoàn tất và tránh gửi trùng.

## 5. Kiểm chứng theo loại thay đổi

| Thay đổi | Nơi kiểm tra trước |
| --- | --- |
| Gemini, login, quota, dừng hoặc retry | `test_gemini_web.py`, `test_login*.py`, `test_quota*.py`, `test_worker_control.py`, `test_desktop_controller.py` |
| ChatGPT, upload, gửi, nhận ảnh | `test_single_submit.py`, `test_upload_attachment.py`, `test_response_detection.py`, `test_image_results.py`, `test_books34_*.py`, `test_regressions.py` |
| UI, bốn phiên, xung đột dữ liệu | `test_web_*.py`, `test_workflow_*.py`, `test_resource_guard.py`, `test_folder_progress*.py` |
| QC/dựng trang | `test_layout*.py` và các tiêu chuẩn trong [BOOK_LAYOUT.md](../BOOK_LAYOUT.md) |
| Bản đóng gói | `verify_packaged_workflows.py` và [RELEASE_CHECKLIST.md](../RELEASE_CHECKLIST.md) |

Các tên test ở trên nằm trong [tests/](../tests/). Chạy nhóm liên quan trước, rồi `python -m unittest discover -s tests -v` khi môi trường đủ dependency/Chromium. Test mô phỏng không thay thế kiểm tra web thật. Khi có quyền thử live, sử dụng bộ ảnh hợp lệ và thư mục thử riêng; kiểm chứng PNG/CSV, và nếu sửa auto-next thì phải thấy lô kế thực sự khởi động. Không dừng job đang chạy tốt để thử một thay đổi tài liệu.

## 6. Khoảng cách giữa bản GitHub và bản chạy thử

- **Baseline `c676713`:** tài liệu Gemini trong README mô tả tự chọn Neon; code baseline còn đường chọn mô hình. Không mô tả việc bỏ Neon như tính năng đã phát hành trên baseline.
- **Hướng vận hành đã chốt, bản sửa cục bộ đang thử:** dùng ô chat đang có, không bắt buộc chọn Neon. Đã có sửa cục bộ cho log chờ, mất lượt sau xác nhận, phản hồi chỉ văn bản ở bước tạo ảnh và cho ảnh sau chạy tiếp. Các thay đổi đó không nằm trong PR đặc tả này; phải đối chiếu lại branch/runtime trước khi dựa vào chúng. Trạng thái ảnh hoãn còn cần tách khỏi lỗi retry chung để tránh lặp lại giữa các lô.
- **Tài liệu chuyên sâu:** [JOB_COMPLETION.md](../JOB_COMPLETION.md) cho hợp đồng job; [BOOK_LAYOUT.md](../BOOK_LAYOUT.md) cho QC; [docs/](./) chứa cả kế hoạch và nhật ký kiểm chứng cũ, không dùng chúng thay cho code khi mâu thuẫn. Sau mỗi thay đổi runtime đáng kể, sửa đặc tả và test cùng PR với thay đổi đó.
