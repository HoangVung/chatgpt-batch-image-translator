# Kế hoạch hoàn thiện luồng tạo ảnh bằng Gemini Web

Ngày lập 09/12/2026 · Nhánh `codex/gemini-web` · Trạng thái **đã triển khai trên nhánh riêng**.

Mốc đóng băng cục bộ của `main` là `2fe116d64c77b1a638929fc217bc83a2a93e723b`, gắn thẻ `freeze/main-before-gemini-web-20261209`. Phần khảo sát và kế hoạch bên dưới mô tả thời điểm trước khi triển khai.

## Kết quả triển khai

- Dùng `gemini_web.py` cho cả bốn sách. Giao diện chính có nút **Đăng nhập · Gemini Neon** riêng từng sách. Khi bắt đầu ảnh, worker kiểm tra phiên, chat trống và mô hình Neon.
- Gửi trực tiếp ba lệnh trong cùng chat. Khi thử trên Web, lệnh ngắn ở bước 5 có lần chỉ nhận được văn bản. Lệnh `IMAGE_PROMPT` yêu cầu rõ ảnh mới với chữ Việt và giữ bố cục. Gemini đã tạo ảnh ngay trong chat. Ứng dụng không mở công cụ tạo ảnh và không tự gửi lại lệnh.
- Tách phần trả lời khỏi dòng mô tả quá trình suy nghĩ. Nhận diện ảnh kết quả nằm trong nút xem ảnh của Gemini, tải bản đầy đủ và kiểm tra PNG trước khi thay tệp. Nếu cần can thiệp, worker trả mã 5 và giữ tên ảnh đang dở.
- Thử thực tế trên giao diện tiếng Việt với ảnh mẫu “The Little Garden”. Đã tải được PNG 2496 × 1664 có tiêu đề “KHU VƯỜN NHỎ”, câu dịch và ba bông hoa. Không dùng ảnh sách cá nhân. Các tình huống hết lượt, ảnh đến muộn, lỗi tải, lô ba ảnh cỡ hai và chạy tiếp được thử bằng dữ liệu mô phỏng.
- Chưa thử bốn phiên đăng nhập thật đồng thời, giao diện Gemini tiếng Anh trên tài khoản thật hoặc sách có bố cục phức tạp.

## Trải nghiệm cần giữ

Người dùng chọn **Google Gemini** cho từng sách và đăng nhập Google trong trình duyệt của sách đó. Từ lúc bấm chạy, toàn bộ ba bước của mỗi ảnh diễn ra trong **cùng một cuộc trò chuyện mới** tại [Gemini Web](https://gemini.google.com/app). Không cần khóa API. Không chuyển ảnh hay bản dịch giữa hai dịch vụ.

| Bước | Hành vi cần giữ | Điều kiện chuyển bước |
|---|---|---|
| 1. Chuẩn bị | Dùng đúng sách, hồ sơ trình duyệt, thư mục, chế độ chạy và điểm bắt đầu | Phiên Google sẵn sàng, cuộc trò chuyện trống |
| 2. Tải ảnh lên | Đính kèm đúng một ảnh nguồn | Tệp đã tải xong trong ô soạn và có thể gửi |
| 3. Chép | Gửi `chép lại nguyên văn` một lần | Phản hồi mới đã hoàn tất, sau đó nghỉ theo cấu hình |
| 4. Dịch | Gửi `dịch bản chép lại` một lần | Bản dịch mới đã hoàn tất, sau đó nghỉ theo cấu hình |
| 5. Tạo ảnh | Gửi `Tạo ảnh với bản dịch` trong chính cuộc trò chuyện đó | Xác định được ảnh mới thuộc câu trả lời cho lệnh này |
| 6. Lưu | Tải bản đầy đủ, kiểm tra và lưu PNG theo quy ước hiện có | Ghi `done` vào `progress.csv` sau khi tệp hợp lệ, cập nhật tiến trình và nghỉ trước ảnh tiếp theo |

Giữ bốn sách độc lập, chạy theo lô, tự chạy lô kế, dừng, tiếp tục, chạy lại lỗi, chạy lại một ảnh và xuất log. Giữ ChatGPT mặc định cho cấu hình mới và giữ dịch vụ đã lưu cho từng sách cũ. Đổi dịch vụ không tự dịch lại ảnh đã hoàn tất. Muốn thay một kết quả thì dùng chức năng chạy lại một ảnh.

## Phần đã có và việc cần làm

| Vị trí trong mã tại mốc đóng băng | Hiện trạng | Hướng xử lý |
|---|---|---|
| `ui/index.html`, `ui/app.js`, `app.pyw`, `desktop/runtime.py` | Đã có lựa chọn Gemini, `service=gemini` và `gemini_profile_dir` | Dùng lại lựa chọn, kiểm tra đăng nhập và việc lưu cấu hình qua lần mở app tiếp theo |
| `desktop/runtime.py` → `build_process_launch` | Gemini của Sách 1–4 đều dùng `run_chatgpt_batch.py`. Riêng ChatGPT Sách 3–4 dùng `run_chatgpt_batch_books34.py` | Giữ cách chọn worker. Tập trung thay đổi Gemini ở worker chính, tránh duy trì thêm bản sao |
| `run_chatgpt_batch.py` → `reset_chat`, `upload_image`, `run_dich_step`, `try_create_image` | Đã có đường vào Gemini và ba lệnh. Lỗi bấm chat mới có thể bị bỏ qua. Một số thông báo và xử lý hạn mức vẫn gắn với ChatGPT | Kiểm tra chat trống, xác nhận từng lượt gửi và tách tín hiệu giới hạn theo dịch vụ |
| `response_reader.py`, `get_image_snapshot` | Đã nhận diện một số cấu trúc Gemini như `model-response` | Gắn phản hồi và ảnh với lượt gửi hiện tại, kiểm tra lại trên giao diện thật |
| `download_gemini_fullsize_image` | Đang ưu tiên mở trình xem, ghi thẳng vào đường dẫn đích và có thể dùng ảnh chụp bản xem trước khi tải lỗi | Ưu tiên nút tải bản đầy đủ trên đúng ảnh. Dùng tệp tạm, kiểm tra và chuẩn hóa PNG trước khi thay tệp đích |

Theo [hướng dẫn Google về tạo, chỉnh sửa và tải ảnh trên máy tính](https://support.google.com/gemini/answer/14286560?co=GENIE.PlatformDesktop&hl=vi), có thể trỏ chuột lên ảnh để tải bản đầy đủ. Cần xác minh nút thực tế, quyền tạo ảnh và cách chọn công cụ với tài khoản thử trước khi chốt cách tự động hóa.

## Các bước triển khai

### 1. Xác lập bộ kiểm thử và thử một ảnh mẫu

- Sửa môi trường giả lập trong `tests/test_layout_integration.py` để cung cấp `pause_between_steps` và `CFG` cho hàm được tách ra kiểm thử. Chạy lại ca lỗi ghi bên dưới và các ca ChatGPT liên quan.
- Dùng ảnh mẫu có chữ, không chứa dữ liệu riêng tư. Kiểm tra thủ công trên Gemini Web từ đăng nhập đến tải bản đầy đủ. Ghi lại dấu hiệu nhận biết tải xong, đang trả lời, tạo ảnh, từ chối và hết lượt bằng mẫu giao diện đã loại dữ liệu cá nhân.
- Thử nguyên văn ba lệnh trước. Nếu Gemini chỉ trả văn bản ở bước cuối, kiểm tra cách bật công cụ tạo ảnh ngay trong chat hiện tại và xác nhận vẫn giữ ảnh nguồn cùng bản dịch. Chỉ điều chỉnh riêng thao tác Gemini khi có bằng chứng cần thiết.

### 2. Tách thao tác Gemini và giữ bộ điều phối chung

- Gom thao tác trình duyệt đặc thù vào mô-đun dự kiến `gemini_web.py`. Dùng lại `process_one`, thứ tự lệnh, thời gian nghỉ từng sách, quản lý lô, khóa tài nguyên, CSV và điểm khôi phục. Giữ các hàm ChatGPT hiện hành và kiểm thử cả hai nhánh dịch vụ.
- Xác nhận đúng trang Gemini, đúng phiên và chat trống trước khi đính kèm. Khi cần đăng nhập hoặc xác minh, dùng nút **Tiếp tục sau can thiệp** hiện có. Nếu chưa sẵn sàng thì dừng tại ảnh đang xử lý.
- Trước mỗi lần gửi, ghi nhận lượt hội thoại và ảnh đang có. Chỉ thử lại thao tác chuẩn bị khi chắc chắn chưa gửi. Nếu nút gửi bị chậm hoặc kết quả chưa rõ, kiểm tra lượt mới và chờ ảnh về muộn. Tạm dừng để kiểm tra nếu vẫn mơ hồ, kể cả khi đang bật tự chạy lô kế.

### 3. Nhận và lưu đúng ảnh

- Chỉ chọn ảnh đã tải xong trong phản hồi mới tương ứng. Loại ảnh nguồn, hình đại diện, lịch sử và ảnh chờ. Nếu có nhiều kết quả mà chưa xác định được ảnh cần lưu thì báo rõ để người dùng kiểm tra.
- Thử tải trực tiếp trên thẻ ảnh, sau đó thử trình xem của chính ảnh đó. Khi tải lỗi, thử tải lại cùng kết quả trước khi nghĩ đến tạo lại. Không ghi nhận ảnh chụp màn hình là bản đầy đủ.
- Ghi tạm cùng thư mục đích, dùng `normalize_image_bytes` và `is_valid_image_file`, sau đó thay tệp đích an toàn. Giữ nguyên kết quả cũ nếu chạy lại thất bại. Ví dụ `26_039.jpg` cho ra `00026_00039VN.png`.

### 4. Xử lý gián đoạn và kiểm tra bốn sách

- Phân biệt lỗi từng ảnh, phiên hết hạn, yêu cầu xác minh, giới hạn tải lên hoặc tạo ảnh, từ chối và lỗi tải xuống. Thông báo ghi đúng dịch vụ, sách, ảnh và bước. Khi hết lượt, giữ ảnh đang dở, ngừng tự chạy và cho phép tiếp tục sau khi tài khoản sẵn sàng. Không kích hoạt chuyển tài khoản ChatGPT.
- Đối chiếu `desktop/web_api.py`, `desktop_controller.py`, `desktop/web_scheduler.py` và [quy ước kết thúc job](../JOB_COMPLETION.md) để giao diện phân biệt chờ can thiệp với lỗi có thể chạy lại. Kiểm tra thao tác dừng trong lúc chờ.
- Bản đầu giữ một hồ sơ Google mỗi sách theo cấu hình sẵn có. Quản lý nhiều tài khoản Google và hậu xử lý bố cục hiện dành riêng cho ChatGPT là các phần cần đánh giá riêng nếu muốn mở rộng. Không sao chép phiên đăng nhập hoặc đưa hồ sơ, cookie, ảnh sách, log cá nhân vào Git.

## Tiêu chí nghiệm thu trước khi nhập vào main

| Phép thử | Kết quả cần đạt |
|---|---|
| Mô phỏng giao diện Việt và Anh | Tải lên chậm, phản hồi nhiều phần, nút gửi chậm và ảnh về muộn đều xử lý đúng. Mỗi lệnh chỉ gửi một lần khi lượt trước còn chưa rõ |
| Ảnh mẫu trên Gemini Web | Một ảnh có chữ đi đủ ba bước trong một chat. Người kiểm tra đối chiếu bản dịch với chữ tiếng Việt trên ảnh, bố cục với nguồn và kích thước với bản tải thủ công |
| Lô ba ảnh, cỡ lô hai | Ba chat riêng, ba PNG đúng tên, ba kết quả hợp lệ. Khởi động lại bỏ qua ảnh đã xong. Thử dừng giữa chừng, chạy lại lỗi và chạy lại một ảnh |
| Lỗi tải, phiên và hạn mức | Tệp hỏng, HTML, bản xem trước hoặc câu trả lời chỉ có chữ không được tính xong. Không ghi đè ảnh cũ khi thất bại, không lặp tự động khi cần can thiệp |
| Bốn sách và tương thích | Chạy thử từng sách với Gemini và chạy xen kẽ hai dịch vụ. Hồ sơ, thời gian nghỉ, log, tiến trình và đầu ra độc lập. Cả hai worker ChatGPT giữ hành vi cũ |
| Đóng gói | Chạy bộ kiểm thử đầy đủ, kiểm tra bản Windows portable mở đúng dịch vụ, lưu phiên và xử lý ảnh mẫu. Cập nhật README theo kết quả đã xác minh |

Nếu gặp lỗi, có thể chọn lại ChatGPT cho lượt tiếp theo. Khi cần đối chiếu mã, dùng thẻ đóng băng. Không xóa thư mục kết quả, CSV hoặc hồ sơ trình duyệt khi quay lại bản trước.

## Kết quả khảo sát ngày 09/12/2026

Đã chạy **11 ca kiểm thử chọn lọc, 10 đạt và 1 lỗi** tại mốc đóng băng. Các ca đạt bao phủ định tuyến bốn sách, cấu hình và hồ sơ, đăng nhập giả lập, đính kèm, nhận diện phản hồi và ảnh, cùng cơ chế chống gửi trùng dùng chung.

Ca `PrimaryWorkerLayoutTests.test_gemini_ignores_chatgpt_layout_flag` dừng với `NameError` tại `pause_between_steps`. Ca này trích riêng hai hàm từ worker và thiếu biến trong môi trường giả lập. Lỗi xảy ra trước bước tải ảnh và chưa cho thấy ứng dụng thật gặp lỗi tương tự. Chưa chạy toàn bộ bộ kiểm thử, đăng nhập Google, gửi ảnh thật hoặc xác nhận chất lượng ảnh Gemini.
