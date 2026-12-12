# Đặc tả hệ thống Free-of-Charges-Books-Translator

Đây là đặc tả dùng chung của toàn ứng dụng: mục tiêu, tính năng, cách tổ chức mã, dữ liệu, giao diện, vận hành và giới hạn. Bắt đầu từ tài liệu này trước khi sửa; xuống tài liệu chuyên sâu chỉ khi cần. Đối chiếu SHA, checkout, bản đóng gói và tiến trình đang chạy; chúng có thể không cùng phiên bản. Phần cuối phân biệt hành vi đã có trên GitHub với thay đổi đang thử.

## 1. Sản phẩm, người dùng và phạm vi

Free-of-Charges-Books-Translator là ứng dụng desktop xử lý hàng loạt ảnh sách/truyện người dùng được phép xử lý. Người vận hành chọn bộ ảnh, thư mục đích, dịch vụ và hồ sơ đã đăng nhập; ứng dụng điều phối từng ảnh từ nguyên bản đến PNG tiếng Việt. Tác nhân AI bảo trì app phải dựa trên trạng thái thật của từng sách, không chỉ trạng thái của cửa sổ đang chọn.

- **Đầu vào:** ảnh nguồn có tên theo quy ước, cài đặt từng sách, phiên web đã đăng nhập. **Đầu ra:** PNG, tiến trình và log; báo cáo hậu xử lý và bằng chứng là tùy chọn.
- **Tích hợp:** điều khiển ChatGPT Web hoặc Gemini Web qua Playwright Chromium với profile cục bộ. Không phải tích hợp API, dịch vụ máy chủ hay hệ thống quản lý tài khoản của nhà cung cấp.
- **Ngoài phạm vi:** không thu thập sách, không tự xuất bản tài liệu, không xác nhận độ đúng bản dịch/công thức chỉ vì tải được PNG, không đồng bộ hay khóa job giữa nhiều máy. Không tự sửa nội dung học thuật để làm cho QC đạt.

## 2. Chức năng và giao diện

| Nhóm | Hành vi |
| --- | --- |
| Bốn không gian sách | Sách 1–4 trong sidebar pywebview. Mỗi sách có nguồn, đích, dịch vụ, tài khoản, cấu hình, tiến trình, log và timer riêng. Chuyển sách chỉ đổi vùng hiển thị, không dừng các lô nền. Ngôn ngữ Việt/Anh, theme sáng/tối/hệ thống và thao tác cửa sổ dùng chung. Tk là phương án dự phòng một phiên, không mặc định có đủ tính năng như pywebview. |
| Thiết lập | Chọn thư mục, số ảnh mỗi lô, điểm bắt đầu, khoảng nghỉ giữa các bước, bật/tắt tự chạy lô sau và thời gian chờ. Cấu hình áp dụng theo bản chụp của lần chạy; không sửa trực tiếp cấu hình đang được worker sử dụng. |
| Hồ sơ trình duyệt | Danh sách tách theo provider và sách. Thêm, đổi tên, chọn, bỏ khỏi danh sách, mở phiên đăng nhập. Bỏ hồ sơ khỏi danh sách không phải xóa thư mục profile hay thu hồi cookie. Quản lý tài khoản trên sách đang chạy bị chặn. Đăng nhập/xác minh thực hiện qua giao diện chính thức của nhà cung cấp. |
| Điều khiển lô | **Chạy** xử lý ảnh đang chờ; **Chạy lại ảnh lỗi** xử lý danh sách lỗi; **Chạy lại một ảnh** cần mục tiêu không mơ hồ. Có **Dừng**, **Tiếp tục sau can thiệp**, **Chạy ngay** và **Hủy đếm ngược**. Chỉ thao tác trên đúng sách đã chọn. |
| Quan sát và phục hồi | Hiển thị tiến độ, trạng thái, log, lý do chờ và tài khoản dùng. Có mở thư mục kết quả, sao chép/xuất/xóa log giao diện. Xuất log không phải xác nhận kết quả đầu ra. Nếu dùng kết quả từ bản cũ, chỉ xác nhận khi đã đối chiếu đúng nguồn. |
| Bố cục | Tùy chọn **Nhất quán trang sách** cho ChatGPT, mặc định tắt, cấu hình theo sách. Có thể xử lý bố cục ảnh đã lưu, tách khỏi lô dịch và không gửi lại prompt. |

## 3. Kiến trúc và ranh giới trách nhiệm

Luồng điều khiển: **UI cục bộ → WebBridge → SessionManager/WebApi → DesktopController → tiến trình worker → Playwright/Chromium → trang ChatGPT hoặc Gemini**. Worker ghi ảnh và tiến trình đĩa rồi trả log/kết quả có cấu trúc về controller; controller quyết định trạng thái UI và lịch lô tiếp theo. Không gọi Playwright từ UI hoặc luồng xử lý yêu cầu dừng.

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

Bridge chỉ nhận thao tác được cho phép. Tác vụ theo sách yêu cầu `session_id` hợp lệ; thao tác cửa sổ, theme và ngôn ngữ dùng chung. UI không suy ra job hoàn tất chỉ từ log chữ. Worker phát các marker `__BATCH_RESULT__=` và `__ACCOUNT_EVENT__=`; controller phân tích chúng cùng mã thoát và gửi sự kiện về đúng phiên. Cần giữ tương thích hợp đồng giữa worker, controller và UI nếu đổi tên marker, payload hay trạng thái. Khi can thiệp, UI gửi lệnh tiếp tục qua stdin; dừng qua tín hiệu cục bộ, để worker đóng trình duyệt ở luồng sở hữu trước.

## 4. Hành vi xử lý và trạng thái

1. **Chuẩn bị:** kiểm tra nguồn, đích, profile và xung đột. Chụp cấu hình, chọn worker, dựng tập ảnh từ nguồn và điểm bắt đầu. Nếu không còn ảnh cần xử lý, không khởi động trình duyệt chỉ để thoát.
2. **Theo ảnh:** tạo chat mới, gắn đúng ảnh và kiểm tra ô nhập; chép nguyên văn, dịch, tạo ảnh lần lượt trong cùng hội thoại. Chỉ tiến bước sau khi thấy phản hồi mới tương ứng. Việc đã bấm nút gửi không đủ chứng minh lượt xuất hiện. Không gửi lại mù quáng khi trạng thái gửi không rõ.
   - Nếu ảnh gốc được xác định là trang trắng, app lưu ngay PNG cùng kích thước vào thư mục kết quả, ghi hoàn tất và không gửi ba prompt hoặc ghi nhận lượt tạo ảnh. Ảnh có nội dung dù thưa (ví dụ chỉ có số trang) vẫn chạy luồng bình thường.
3. **Lưu:** tìm ảnh mới từ lượt tạo ảnh, tải, xác thực và chuẩn hóa PNG; ghi trạng thái hoàn tất sau khi lưu. Giữ ảnh đã hợp lệ; nếu chạy lại một ảnh đã có kết quả, giữ bản cũ đến khi có bản thay thế hợp lệ. Sai hoặc không rõ liên kết lượt phản hồi không được tính là thành công.
4. **Kết thúc lô:** controller dùng kết quả lô và trạng thái job để quyết định tự chạy tiếp, retry có giới hạn, chờ thao tác hoặc kết thúc. Lô và job không đồng nghĩa. `0` là chạy bình thường, chỉ `job.state=complete` mới xác nhận xong phạm vi; `1` lỗi vận hành; `2` có lỗi ảnh; `3` không tiến triển; `4` chờ hạn mức ChatGPT; `5` Gemini tạm dừng. Hết hạn mức, cảnh báo, dừng thủ công và ảnh hỏng không phải cùng trạng thái. Xem [JOB_COMPLETION.md](../JOB_COMPLETION.md) cho quy tắc chi tiết.

### Luồng riêng theo dịch vụ

- **ChatGPT:** worker chuẩn cho Sách 1/2; Sách 3/4 dùng worker ChatGPT tách riêng. Cả hai phải giữ quy tắc upload một ảnh, xác nhận lượt gửi, tải đúng ảnh và xử lý cảnh báo hoạt động bất thường. Hạn mức tạo ảnh, cảnh báo bất thường và phiên chưa đăng nhập là các nhánh riêng. Cơ chế tài khoản dự phòng chỉ theo thiết lập; không xem cảnh báo bảo vệ tài khoản là tín hiệu đổi tài khoản.
- **Gemini:** dùng worker chuẩn cho mọi sách, qua adapter `gemini_web.py`. Dùng profile Gemini, bộ nhận diện chat/lượt phản hồi, gửi và tải riêng. Với URL hội thoại chắc chắn, có thể khôi phục đúng chat một lần khi điều kiện phù hợp, không gửi lặp lượt đã xác nhận. Gemini tạm dừng thì không tự chuyển qua ChatGPT. Phân biệt hành vi chọn mô hình ở baseline với bản đang thử, xem mục 8.
- **Các tình huống bất thường:** nếu Chrome mất lượt, app đứng nhưng trình duyệt còn trả lời, hoặc trình duyệt tự đóng, dùng [skill phục hồi](../.agents/skills/batch-image-recovery/SKILL.md). Khoảng 60 giây là mốc quan sát, không phải hạn ngắt. Xem màn hình app và Chrome, rồi đối chiếu log/checkpoint/PNG. Không khởi chạy hai job vào cùng output, không bỏ qua màn hình xác minh.

### Giám sát một job dịch hết sách

- Đây là quy trình **người vận hành hoặc tác nhân giám sát bên ngoài app**; không phải tính năng chụp ảnh hay tự sửa mỗi 5 phút của app. Khi nhận theo dõi đến hết sách, đặt lịch kiểm tra **mỗi 5 phút** trên đúng máy cho đến khi xác minh hoàn tất hoặc người dùng yêu cầu dừng.
- Mỗi kỳ chụp **màn hình app của đúng sách**. Nếu app ngừng giữa lô hoặc không tiến triển, xem thêm Chrome đúng phiên nếu còn mở; nếu Chrome đã đóng thì đọc log cuối. Đối chiếu bước chép/dịch/tạo ảnh, checkpoint, CSV và ảnh đầu ra. Ảnh chụp chỉ hiện hình nền/đen không xác nhận app đã dừng hay máy đã khóa.
- Nếu lô còn tiến triển thì để nguyên. Nếu đã xác nhận lỗi tạm thời có thể phục hồi, dùng nút phù hợp trong app để chạy tiếp từ ảnh chưa hoàn tất; xác minh không có worker trùng, không gửi lại lệnh chưa rõ trạng thái và không đụng ảnh hợp lệ. Nếu chưa thể chạy tiếp an toàn, ghi đúng điểm dừng và báo một lần khi cần can thiệp. Không lách hạn mức hay xác minh, không tự đổi tài khoản.
- Phân biệt **tự dừng giữa lô**, **chờ giữa hai lô** và **đã xong cả sách**. Chỉ xác nhận tự sang lô khi thấy lô mới chạy mà không cần người bấm. Chỉ kết thúc giám sát khi đã đối chiếu đủ từng ảnh nguồn của **toàn bộ sách** với PNG hợp lệ và trạng thái tương ứng, kể cả ảnh bỏ sót trước điểm bắt đầu của lô gần nhất. Xem [skill phục hồi](../.agents/skills/batch-image-recovery/SKILL.md) để thao tác.

#### Tạo và quản lý lịch giám sát

1. **Tìm lịch hiện có** theo cặp máy + job (sách, workflow, nhà cung cấp, thư mục kết quả). Nếu đã có lịch cho đúng job thì cập nhật lịch đó; không tạo lịch trùng. Lịch giám sát job tách khỏi lịch đồng bộ GitHub.
2. **Tạo lịch lặp mỗi 5 phút** trên công cụ lập lịch của tác nhân, theo múi giờ người vận hành (Việt Nam: `Asia/Ho_Chi_Minh`). Lưu trong nhiệm vụ: máy/workflow chính xác, nhà cung cấp, cách xác định đúng thư mục kết quả, mốc tiến độ đã kiểm chứng, cách chụp màn hình và đối chiếu đầu ra, phạm vi được phép khôi phục, nơi nhận thông báo và điều kiện dừng. Không ghi mật khẩu, cookie, ảnh sách hay đường dẫn riêng của một lần chạy vào tài liệu repo. Xác minh lịch đã bật và có lần chạy kế tiếp; lưu link lịch vào Activity của job nếu có.
3. **Mỗi lần lịch chạy**, chỉ thao tác trên đúng máy và đúng job theo quy trình ở trên. Ghi thời điểm, tiến độ và bằng chứng vào cùng Activity theo dõi. Nếu người dùng yêu cầu báo sau mỗi kỳ, gửi một tin ngắn sau khi kiểm tra: giờ, số ảnh, trạng thái và thao tác khôi phục nếu có. Mặc định chỉ báo khi có vướng mắc mới cần can thiệp hoặc khi đã xác minh xong cả sách. Nếu máy tạm không truy cập được, ghi rõ chưa kiểm chứng và thử lại kỳ sau, không suy ra app đã dừng.
4. **Tắt đúng lịch của job** khi đã đối chiếu đủ toàn bộ ảnh của sách hoặc người dùng yêu cầu dừng. Không tự tắt chỉ vì xong một lô, app tạm dừng hay máy mất kết nối.

## 5. Dữ liệu, cấu hình và quyền ghi

| Dữ liệu | Vị trí và quy tắc |
| --- | --- |
| Cấu hình bền vững | `app_settings.json` cho Sách 1; `workflows/book-{2,3,4}/app_settings.json` cho các sách còn lại, tính từ thư mục dữ liệu app. Windows mặc định ở thư mục app; macOS dùng `~/Library/Application Support/Batch-WebAI-translator/` (tự động giữ tương thích thư mục cũ `ChatGPT Batch Translator` nếu đã tồn tại, và tương tự cho cache profile/resource lock trên Windows để không gián đoạn workflow hiện có). Backend đặt mặc định ở [desktop/runtime.py](../desktop/runtime.py) và xử lý tương thích cấu hình cũ. |
| Cấu hình lúc chạy | Các khóa chính: `image_folder`, `download_folder`, `service`, `batch_size`, `start_from`, `auto_next_enabled`, `auto_next_delay_minutes`; các khóa tài khoản active và profile độc lập theo provider. Runtime truyền snapshot `BATCH_TRANSLATOR_SETTINGS_FILE` cùng các biến `RUN_MODE`, `SERVICE`, `START_FROM`, `BATCH_SIZE`; mode là `main`, `retry`, `force`, `login`. Bản đóng gói dùng `--worker`; source gọi worker Python trực tiếp. |
| Ảnh nguồn và PNG | Nguồn `<số_trang>_<số_thứ_tự>.<jpg\|jpeg\|png\|webp>`; đích `{số_trang:05d}_{số_thứ_tự:05d}VN.png`. Tên đích cũ theo số trang chỉ hợp lệ khi không mơ hồ. Số trang in, chỉ số xử lý và tên file là các khái niệm khác nhau. Không ghi đè nguồn. |
| Tiến trình và danh tính output | `progress.csv` là lịch sử, xét bản ghi mới nhất theo tên file nguồn và đối chiếu PNG; `done` thiếu PNG hợp lệ không được tính. `job_checkpoint.json` là ảnh chụp trạng thái gần nhất, không chứng minh tiến trình còn sống. `workflow_output.json` nhận dạng nguồn tương ứng với thư mục đích; chỉ xác nhận output cũ khi đúng nguồn. |
| Log và tiện ích lỗi | UI có log riêng theo sách; xuất log vào `process_log.txt`. [export_failed.py](../export_failed.py) xuất `failed_list.csv`; [retry_failed.py](../retry_failed.py) gom ảnh lỗi cho thao tác thủ công. Các tiện ích không thay thế điều phối retry của app. |
| Profile và dữ liệu riêng tư | Profile chính/dự phòng phải tách giữa các sách và không chồng với input/output. Không chia sẻ nguyên profile, mật khẩu, cookie, checkpoint chứa đường dẫn cá nhân, log thật, cấu hình hay ảnh sách lên repo công khai. |

[resource_guard.py](../resource_guard.py) kiểm tra đường dẫn chuẩn hóa, chồng lấn và khóa tài nguyên cục bộ. Không coi khóa trên cùng máy/người dùng hệ điều hành là khóa phân tán giữa các máy. Các sách chạy song song vẫn dùng chung tài nguyên máy; nhiều profile đăng nhập cùng tài khoản vẫn có thể cùng chịu một hạn mức của nhà cung cấp.

## 6. Bố cục, hậu kiểm và chứng cứ

Phân biệt ba lớp để không nâng một kết quả thử nghiệm thành thành phẩm:

1. **QC/chuẩn hóa ảnh đã tải:** chỉ ChatGPT bật tùy chọn mới chạy hook hậu xử lý trong worker; Gemini không dùng hook này. Profile JSON đặt khổ, lề, vùng và ngưỡng. [layout_pipeline.py](../layout_pipeline.py) cũng chạy offline trên cặp ảnh hoặc danh sách có sẵn. Báo cáo, bản đánh dấu và ảnh chuẩn hóa nằm tách khỏi PNG gốc; lỗi QC không biến ảnh dịch hợp lệ thành lỗi gửi prompt.
2. **Bằng chứng và liên kết:** các chế độ tùy chọn lưu nội dung/metadata, hash nguồn–kết quả, kiểm tra quan hệ giữa lượt dịch và lượt tạo ảnh. Hash và fixture khớp chỉ cho thấy nhất quán dữ liệu, không chứng minh phiên thật hay nội dung đúng. Thiếu dữ kiện hoặc đối chiếu độc lập thì giữ trạng thái chưa xác minh.
3. **Dựng lại trang:** các CLI/prototype offline phục vụ thử bố cục, giữ nguồn và ảnh tải nguyên trạng, không tự phát hành. Chỉ kết luận chất lượng toán học, hình vẽ hay thứ tự đọc sau hậu kiểm có căn cứ. File và trạng thái chi tiết: [BOOK_LAYOUT.md](../BOOK_LAYOUT.md).

## 7. Vận hành, triển khai và bảo trì

- **Từ source:** cài dependency từ [requirements.txt](../requirements.txt), cài Chromium đúng phiên bản Playwright, mở `app.pyw`. Khi sửa lỗi source trên Windows, để lô đang chạy tốt chạy tiếp; nếu phải khởi động lại thì dừng đúng worker, dùng shortcut trỏ đúng `app.pyw`, không build EXE chỉ để thử.
- **Đóng gói riêng:** Windows dùng [build_portable.ps1](../build_portable.ps1) và phân phối cả thư mục portable; macOS dùng [build_macos.sh](../build_macos.sh) để tạo bundle. Kiểm tra profile mới, browser đi kèm và quyền truy cập thư mục trên máy đích. Bản đóng gói không tự đổi theo file source. Xem [hướng dẫn portable](../PORTABLE_README.md) và [checklist phát hành](../RELEASE_CHECKLIST.md).
- **Chẩn đoán:** báo đúng máy, SHA/runtime, sách, provider, bước, ảnh nguồn và mốc cuối có bằng chứng. Dùng log, checkpoint, màn hình và file thật phối hợp; báo đúng phần chưa kiểm chứng. Quy trình giữ dữ liệu riêng: [SECURITY.md](../SECURITY.md).
- **Khi thay đổi hệ thống:** cập nhật đặc tả và test liên quan cùng thay đổi code. [Bản đồ kiểm thử](VERIFICATION_GUIDE.vi.md) phục vụ xác minh, không thay thế đặc tả sản phẩm này.

### Thay đổi sau rà soát 12/12/2026

- Các lệnh đóng gói ghi vào thư mục riêng theo từng lần build. Đường dẫn chính xác xuất hiện ở cuối nhật ký. Không phân phối bản đã đăng nhập.
- Chế độ so sánh nguồn tùy chọn trong bản Python dùng `requirements-layout.txt`. Bản Windows chuẩn loại NumPy. Nếu thiếu thư viện, app thông báo giới hạn và giữ ảnh dịch. Bật kiểm tra ảnh không tự thu thập văn bản cho Full Reflow.
- Nhật ký hiển thị giới hạn các dòng gần nhất. Sao chép và xuất từ WebView vẫn dùng toàn bộ lịch sử cho đến khi xóa log. Phần cũ nằm trong tệp tạm của phiên làm việc.
- Quy tắc dừng sau thao tác gửi chưa xác nhận và đối chiếu ảnh cũ được mô tả trong [JOB_COMPLETION.md](../JOB_COMPLETION.md).

## 8. Phân biệt phiên bản và tài liệu lịch sử

- **Baseline `c676713`:** tài liệu Gemini trong README mô tả tự chọn Neon; code baseline còn đường chọn mô hình. Không mô tả việc bỏ Neon như tính năng đã phát hành trên baseline.
- **Hướng vận hành đã chốt, bản sửa cục bộ đang thử:** dùng ô chat đang có, không bắt buộc chọn Neon. Đã có sửa cục bộ cho log chờ, mất lượt sau xác nhận, phản hồi chỉ văn bản ở bước tạo ảnh và cho ảnh sau chạy tiếp. Các thay đổi đó không nằm trong PR đặc tả này; phải đối chiếu lại branch/runtime trước khi dựa vào chúng. Trạng thái ảnh hoãn còn cần tách khỏi lỗi retry chung để tránh lặp lại giữa các lô.
- **Tài liệu chuyên sâu:** [JOB_COMPLETION.md](../JOB_COMPLETION.md) cho hợp đồng job; [BOOK_LAYOUT.md](../BOOK_LAYOUT.md) cho QC; [docs/](./) chứa cả kế hoạch và nhật ký kiểm chứng cũ, không dùng chúng thay cho code khi mâu thuẫn. Sau mỗi thay đổi runtime đáng kể, sửa đặc tả và test cùng PR với thay đổi đó.
