# Free-of-Charges-Books-Translator

**Tiếng Việt** | [English](#english)

Ứng dụng desktop giúp xử lý hàng loạt ảnh sách/truyện bằng ChatGPT hoặc Google Gemini: upload ảnh, yêu cầu chép lại nguyên văn, dịch bản chép lại, tạo ảnh Việt hóa, tải ảnh kết quả và ghi tiến trình để có thể chạy tiếp hoặc retry.

### Điểm khác biệt

- **Dùng chat web, không cần API key hay trả phí API.** App thao tác trên ChatGPT Web hoặc Gemini Web bằng tài khoản web hiện có của bạn. Nếu quyền truy cập và hạn mức web hiện có đủ, không phát sinh thêm phí. Hạn mức tải ảnh, nhắn tin và tạo ảnh của tài khoản web vẫn áp dụng.
- **Tự động dịch từ trang đầu đến trang cuối.** Khi bật tự chạy lô kế tiếp, app lần lượt chép, dịch, tạo và lưu ảnh tiếng Việt. Tiến trình được lưu để chạy tiếp khi bị gián đoạn, không phải làm tay từng trang. Nếu cần đăng nhập lại hoặc hết hạn mức, app có thể phải tạm dừng.
- **Bản dịch gần bố cục sách gốc.** Kết quả vẫn theo từng trang, hướng tới giữ cách trình bày, công thức, bảng và hình minh họa. Mức độ giống tùy chất lượng ảnh nguồn và kết quả AI; nên soát lại trước khi ghép PDF.

![Giao diện Free-of-Charges-Books-Translator: bốn phiên sách, cấu hình, nhật ký và tiến độ lô](docs/images/batch-webai-translator.webp)

*Giao diện hiện tại trên `main`, hiển thị bằng dữ liệu mẫu. Thanh bên theo dõi từng sách; cụm Thao tác ở dưới điều khiển sách đang chọn.*

> Dự án này là công cụ tự động hóa cá nhân, không phải sản phẩm chính thức của OpenAI/ChatGPT hay Google Gemini. Người dùng chịu trách nhiệm đảm bảo họ có quyền xử lý, dịch, tạo lại, lưu trữ và phân phối nội dung được đưa vào app.

### Video minh họa

![GIF mô phỏng quy trình dịch sách: tách PDF gốc thành ảnh, chọn sách, tự động chép, dịch và tạo ảnh, soát đủ trang, rồi ghép PDF tiếng Việt](docs/images/book-translation-workflow.gif)

*GIF 17 giây, dùng giao diện thật với dữ liệu mẫu và thời gian rút gọn. Bước tách và ghép PDF dùng Vung PDF Tools, là app riêng.*

## Bắt đầu nhanh

1. Tải bản Windows portable từ [GitHub Releases](https://github.com/HoangVung/Free-of-Charges-Books-Translator/releases) hoặc [chạy từ source](#chạy-từ-source). Giải nén cả thư mục portable, không tách riêng `.exe`.
2. Chọn một tab **Sách 1–4**, một dịch vụ (**ChatGPT** hoặc **Google Gemini**) và đăng nhập trong phiên trình duyệt do app mở. Chọn thư mục ảnh nguồn `-ZH` và đích `-V` riêng cho sách đó.
3. Chọn số ảnh mỗi lô, bật **Tự chạy batch tiếp theo** nếu cần, **Lưu cấu hình** rồi bấm **Chạy**. Để trống **Bắt đầu từ ảnh** nếu muốn app rà toàn bộ thư mục và bỏ qua kết quả hợp lệ; chỉ nhập khi cần giới hạn điểm bắt đầu.
4. Xem **Nhật ký xử lý**, tiến độ lô và **Cả thư mục** ở thanh bên. Một lô `10/10` không có nghĩa cả sách đã xong: đối chiếu từng ảnh nguồn với PNG tiếng Việt và `progress.csv`, kể cả trang nằm trước điểm bắt đầu.
5. Với quy trình từ PDF nguồn đến PDF Việt, dùng [skill `dich-sach`](.agents/skills/dich-sach/SKILL.md). Vung PDF Tools là công cụ riêng để tách ảnh và ghép PDF, không phải một tab của app dịch.

## Tài liệu hệ thống

- [Đặc tả hệ thống dùng chung](docs/SYSTEM_SPEC.vi.md): chức năng, kiến trúc, dữ liệu, vận hành và đóng gói. Xem [mục 8](docs/SYSTEM_SPEC.vi.md#8-phân-biệt-phiên-bản-và-tài-liệu-lịch-sử) để phân biệt hành vi Gemini trên GitHub với bản đang thử cục bộ.
- [Điểm bắt đầu cho tác nhân AI](AGENTS.md) và [hướng dẫn kiểm chứng](docs/VERIFICATION_GUIDE.vi.md).

## Tính năng

- Chọn thư mục ảnh gốc và thư mục lưu ảnh đã Việt hóa.
- Bốn sách **Sách 1 / Sách 2 / Sách 3 / Sách 4** ở sidebar trái trong giao diện Liquid Glass, chạy song song với cấu hình, tài khoản, tiến trình và log riêng.
- Hỗ trợ 2 dịch vụ AI: **ChatGPT** và **Google Gemini** với profile trình duyệt riêng biệt.
- Quản lý hồ sơ đăng nhập ChatGPT và Gemini theo từng sách và dịch vụ. Thanh bên phân biệt tài khoản đang chọn, tài khoản thử gần nhất và thông báo hạn mức nếu có. Mốc dự kiến khôi phục không phải xác nhận đã có lượt.
- Chạy theo batch, lưu tiến trình chi tiết vào `progress.csv`.
- Quy chuẩn định dạng tên file đầu vào và đầu ra để tránh xung đột hoặc ghi đè.
- Tiếp tục từ ảnh bất kỳ bằng ô `Bắt đầu từ ảnh`.
- Chạy lại ảnh lỗi hoặc chạy lại một ảnh được chỉ định (Force Rerun với cơ chế dừng an toàn nếu tên mơ hồ).
- Quản lý vòng đời job qua exit code chuẩn và tự động lập lịch chạy batch tiếp theo (xem [JOB_COMPLETION.md](JOB_COMPLETION.md)).
- Tự động mở trình duyệt bằng Playwright Chromium với profile riêng cho từng dịch vụ.
- Giao diện Liquid Glass riêng với theme Sáng, Tối và Hệ thống; giao diện Tk chỉ là phương án dự phòng tương thích.
- Xuất log (`Xuất log`) ra file và sao chép log (`Copy log`) nhanh vào clipboard.
- Bộ tiện ích đi kèm: xuất danh sách lỗi (`export_failed.py`), gom ảnh lỗi chạy lại (`retry_failed.py`) sử dụng module chung `progress_utils.py`.
- Bộ kiểm thử tự động tích hợp trong thư mục `tests/`.
- Hỗ trợ build portable trên Windows và `.app` trên macOS.

## Dịch bốn sách song song

1. Mở lại app từ mã nguồn đã cập nhật hoặc bản EXE được build từ mã nguồn này. Giao diện Liquid Glass có **Sách 1–4** ở sidebar trái; Tk dự phòng vẫn chạy một phiên.
2. **Sách 1/Sách 2** giữ cấu hình và đường dẫn dữ liệu hiện có. **Sách 3/Sách 4** có nguồn/kết quả trống để chọn sách mới; đăng nhập bằng profile riêng của từng sách. Chuyển sách không dừng tác vụ đang chạy. Có thể chọn sách bằng phím lên/xuống, Home/End.
3. Bốn thư mục kết quả phải riêng biệt, không lồng nhau và không chồng lên nguồn hoặc profile. Các nhóm profile cũng phải tách biệt, kể cả tài khoản dự phòng. App sẽ chặn cấu hình xung đột.
4. Nếu dùng thư mục kết quả đã có từ phiên bản cũ, kiểm tra đúng nguồn sách rồi bấm **Xác nhận kết quả cũ** một lần. App chỉ thêm `workflow_output.json` để ghi nhận nguồn; ảnh và `progress.csv` hiện có được giữ nguyên. Không xác nhận nếu kết quả thuộc sách khác.
5. Bấm chạy trên từng sách. Dừng, tiếp tục, retry, tự chạy batch tiếp theo và xuất log áp dụng cho sách đang chọn; sidebar vẫn hiển thị tiến độ hoặc trạng thái cần thao tác của các sách nền.

Cấu hình Sách 1 nằm ở `app_settings.json`; Sách 2/3/4 lần lượt nằm ở `workflows/book-2/app_settings.json`, `workflows/book-3/app_settings.json`, `workflows/book-4/app_settings.json` trong thư mục dữ liệu app. Mỗi worker nhận bản chụp cấu hình riêng khi khởi động. Không sao chép profile đang mở sang sách khác.

Khóa tài nguyên phối hợp giữa các tiến trình của phiên bản mới trên cùng máy và cùng người dùng hệ điều hành. Khóa này không phối hợp giữa nhiều máy qua Google Drive và không chặn công cụ ngoài hoặc phiên bản cũ ghi vào output. Các profile đăng nhập cùng một tài khoản vẫn có thể chịu hạn mức chung. Bốn browser dùng chung CPU/RAM/mạng của máy; chất lượng AI và tốc độ thực tế cần kiểm tra với sách của bạn.

Chi tiết triển khai, bằng chứng kiểm thử và các mục cần thử thủ công: [Kiểm chứng bốn workflow](docs/FOUR_BOOK_WORKFLOWS_VERIFICATION.vi.md). [Kế hoạch triển khai](docs/FOUR_BOOK_WORKFLOWS_SIDEBAR_PLAN.vi.md) ghi lại khảo sát và phạm vi thay đổi.

## Quy ước định dạng tên file

Để chương trình sắp xếp thứ tự và xử lý chính xác, file ảnh đầu vào **bắt buộc** phải tuân theo cấu trúc sau:

### 1. File đầu vào (Input)
- **Cấu trúc:** `<số_trang>_<số_thứ_tự>.<phần_mở_rộng>`
- **Các định dạng đuôi hỗ trợ:** `.jpg`, `.jpeg`, `.png`, `.webp` (không phân biệt chữ hoa/thường).
- **Ví dụ hợp lệ:**
  - `26_039.jpg`: Trang 26, ảnh thứ 39.
  - `74_100.jpg`: Trang 74, ảnh thứ 100.
  - `73_129.png`: Trang 73, ảnh thứ 129.
- *Lưu ý:* Cả phần số trang và số thứ tự ảnh bắt buộc phải là số nguyên (`int`).

### 2. File đầu ra (Output)
- Tên file đầu ra được tự động chuẩn hóa dạng 5 chữ số đệm 0 cùng hậu tố `VN.png`:  
  `{số_trang:05d}_{số_thứ_tự:05d}VN.png` (Ví dụ: `26_039.jpg` $\rightarrow$ `00026_00039VN.png`, `73_129.jpg` $\rightarrow$ `00073_00129VN.png`).
- Cơ chế này tránh ghi đè kết quả khi một trang có nhiều ảnh cắt. Kết quả theo tên cũ (như `00073VN.png`) chỉ được giữ nhận diện khi trang nguồn có đúng 1 ảnh duy nhất.

## Luồng xử lý

Với mỗi ảnh, app sẽ:

1. Mở cuộc chat mới trên dịch vụ đã chọn (**ChatGPT** hoặc **Google Gemini**).
2. Upload ảnh.
3. Gửi prompt `chép lại nguyên văn`.
4. Đợi AI phản hồi xong.
5. Gửi prompt `dịch bản chép lại`.
6. Đợi bản dịch.
7. Gửi prompt `Tạo ảnh với bản dịch`.
8. Tải ảnh kết quả về thư mục output.

### Dùng Google Gemini

Chọn **Google Gemini** trên đúng tab sách, chọn hồ sơ riêng và bấm nút **Đăng nhập** của Gemini. Ba bước chép, dịch và tạo ảnh dùng cùng một cuộc chat cho mỗi ảnh; không cần khóa API cho luồng web. Chỉ bản tải đầy đủ, đã kiểm tra và chuyển sang PNG, được tính là đầu ra.

**Khác biệt giữa phiên bản:** mã trên `main` hiện vẫn thử chọn mô hình **Neon** khi mở chat mới. Một số bản thử cục bộ dùng ô chat hiện tại và không buộc chọn Neon; không giả định chúng giống bản trên GitHub. Nếu log báo không tìm thấy Neon, xem [ghi chú phiên bản](docs/SYSTEM_SPEC.vi.md#8-phân-biệt-phiên-bản-và-tài-liệu-lịch-sử) trước khi chạy tiếp.

Nếu app yêu cầu can thiệp, đối chiếu đúng ảnh và đúng lượt trong Chrome. Khi lệnh đã xuất hiện đúng cuộc chat, dùng **Tiếp tục sau can thiệp** để app đọc lại thay vì gửi lần nữa. Nếu Gemini trả văn bản thay cho ảnh, hết lượt hoặc cần xác minh, kiểm tra nhật ký trước khi chạy lại. Đừng tính văn bản hay ảnh xem trước là kết quả. Xem [hướng dẫn khôi phục lô](.agents/skills/batch-image-recovery/SKILL.md).

## Yêu cầu

- Python 3.9 trở lên.
- Tài khoản ChatGPT hoặc Google đăng nhập trong browser do Playwright mở.
- Kết nối internet.
- Windows hoặc macOS.

## Chạy từ source

```powershell
python -m pip install -r requirements.txt
python -m playwright install chromium
python app.pyw
```

Nếu máy Windows dùng Python launcher:

```powershell
py -3 -m pip install -r requirements.txt
py -3 -m playwright install chromium
py -3 app.pyw
```

## Khi ảnh đã hiện nhưng app vẫn chờ hoặc chưa lưu

- Nếu log còn ở `Chờ ảnh mới` và chưa có `Tải ảnh vào`, app chưa nhận diện được ảnh kết quả. Bộ nhận diện hỗ trợ cả khung tạo ảnh nằm ngoài phần văn bản trả lời; dòng `Nhận diện ảnh` giúp kiểm tra khi giao diện thay đổi.
- App kiểm tra quyền ghi thư mục VN trước khi mở trình duyệt. Khi tải trực tiếp thất bại, app thử tải bằng phiên đăng nhập, rồi đọc ảnh đã tải trên trang ở độ phân giải gốc. File được kiểm tra và chuyển sang PNG trước khi ghi; log `Đã lưu ảnh` ghi đường dẫn thực tế.
- Nút `Xuất log` lưu nhật ký hiện tại vào `process_log.txt` trong thư mục output; nút `Copy log` chép toàn bộ nhật ký vào clipboard.
- Khi retry, nếu tên file trong `progress.csv` không tồn tại tại thư mục ảnh gốc đang chọn, `failed_retry/missing_files.txt` liệt kê các tên cũ bị thiếu. Nếu đã đổi tên hoặc di chuyển ảnh, chọn lại thư mục nguồn và chạy chính với tên file hiện tại.
- Để kiểm tra một ảnh sau khi cập nhật: mở lại app, chọn đúng hai thư mục, nhập tên đầy đủ như `26_039.jpg` vào `Bắt đầu từ ảnh`, rồi bấm chạy lại một ảnh. Bản `.exe` cần được build lại để nhận thay đổi mã nguồn.

Chạy kiểm thử (có dùng Chromium để kiểm tra nhận diện và tải ảnh trên trang mô phỏng, không đăng nhập ChatGPT):

```powershell
python -m unittest discover -s tests -v
```

Có thể đặt biến môi trường `BATCH_TEST_BROWSER` tới đường dẫn Chrome/Chromium đã cài nếu không dùng Chromium của Playwright.

## Build Windows portable

```powershell
powershell -ExecutionPolicy Bypass -File .\build_portable.ps1
```

Hoặc chạy:

```powershell
.\build_portable.bat
```

Mỗi lần build tạo thư mục mới. Xem đường dẫn chính xác ở cuối nhật ký build.

```text
dist\<build-id>\Free-of-Charges-Books-Translator\
```

Hãy gửi cả thư mục `Free-of-Charges-Books-Translator`, không chỉ gửi riêng file `.exe`.

## Build macOS app

Chạy trên máy Mac:

```bash
python3 -m venv .venv
source .venv/bin/activate
chmod +x build_macos.sh
./build_macos.sh
```

Hoặc double-click:

```text
build_macos.command
```

Khi clone source trên macOS, chạy một lần trước khi double-click:

```bash
chmod +x build_macos.command
```

Mỗi lần build tạo thư mục mới. Xem đường dẫn chính xác ở cuối nhật ký build.

```text
dist/release-<id>/Free-of-Charges-Books-Translator.app
```

Nếu macOS chặn app chưa sign/notarize, hãy right-click app, chọn **Open**, hoặc bỏ quarantine:

```bash
xattr -dr com.apple.quarantine "dist/release-<id>/Free-of-Charges-Books-Translator.app"
```

## Dữ liệu cá nhân và file không nên commit

Không đưa các thư mục/file sau lên GitHub hoặc vào bản phát hành công khai:

- `chatgpt_auto_profile`
- `gemini_auto_profile`
- `images`
- `images_vn`
- `app_settings.json`
- `progress.csv`
- các thư mục output/build cá nhân

Mỗi người dùng nên có profile ChatGPT, thư mục ảnh và cấu hình riêng trên máy của họ.

## Public repo và đóng góp

- License: xem [LICENSE](LICENSE).
- Hướng dẫn đóng góp: xem [CONTRIBUTING.md](CONTRIBUTING.md).
- Báo cáo vấn đề bảo mật hoặc dữ liệu nhạy cảm: xem [SECURITY.md](SECURITY.md).
- Trước khi tạo release công khai: xem [RELEASE_CHECKLIST.md](RELEASE_CHECKLIST.md).
- Quy định kết thúc job: xem [JOB_COMPLETION.md](JOB_COMPLETION.md).

Khi mở issue, đừng đăng cookie, session ChatGPT, profile browser, ảnh riêng tư, log có đường dẫn cá nhân, hoặc nội dung sách/truyện không có quyền chia sẻ.

## Ghi chú macOS

Trên macOS, settings và profile mặc định được lưu tại:

```text
~/Library/Application Support/Batch-WebAI-translator/
```

Các bản cài đặt trước đây đã có thư mục `~/Library/Application Support/ChatGPT Batch Translator/` sẽ tự động tiếp tục dùng thư mục cũ để không mất cấu hình hay workflow hiện có.

Một số thư mục như Desktop, Documents hoặc Downloads có thể cần cấp quyền trong:

```text
System Settings > Privacy & Security > Files and Folders
```

---

## English

### What makes it different

- **Uses web chat, with no API key or metered API charges.** The app works through ChatGPT Web or Gemini Web using your existing account. If your current web access and limits are enough, there is no additional service cost. Web upload, messaging, and image-generation limits still apply.
- **Automates translation from the first page to the last.** With automatic batch chaining enabled, the app transcribes, translates, generates, and saves Vietnamese page images. It saves progress so you can resume after interruptions instead of processing each page by hand. Account sign-in or usage limits can still pause a run.
- **Keeps the translated book close to the original layout.** Page-by-page output aims to retain the original formatting, formulas, tables, and illustrations. Fidelity varies with the source and AI output, so review the pages before assembling the PDF.

![English interface of Free-of-Charges-Books-Translator showing four book workflows, settings, process log, and batch progress](docs/images/batch-webai-translator-en.webp)

*English interface shown with sample data. Raw worker and provider log messages remain in their original language for troubleshooting.*

Desktop app for batch-processing book/comic images with ChatGPT or Google Gemini: upload an image, ask AI to transcribe it verbatim, translate the copied text, generate a localized image, download the result, and keep progress so the batch can continue or retry later.

> This is a personal automation tool, not an official OpenAI/ChatGPT or Google Gemini product. Users are responsible for making sure they have the rights to process, translate, recreate, store, and distribute any content they use with the app.

For architecture, data, operations, packaging, and the distinction between released and experimental behavior, see the [shared system specification (Vietnamese)](docs/SYSTEM_SPEC.vi.md). AI agents should start with [AGENTS.md](AGENTS.md).

[Watch the 17-second workflow demo](#video-minh-họa) (Vietnamese captions, sample data), from the source PDF to the translated PDF.

## Quick Start

Download the full Windows portable ZIP from [GitHub Releases](https://github.com/HoangVung/Free-of-Charges-Books-Translator/releases) or [run from source](#run-from-source). Choose **English** under **Language** in the lower-left sidebar. Then select a book tab, provider, and separate source/output folders, save, and run. Check the batch counter and the folder counter separately: a finished batch does not prove all pages are present. For PDF preparation and final assembly with the separate Vung PDF Tools app, see the [book translation skill (Vietnamese)](.agents/skills/dich-sach/SKILL.md).

## Features

- Select input and output image folders.
- Four **Book 1 / Book 2 / Book 3 / Book 4** workflows in the left sidebar, with independent settings, accounts, progress, and logs.
- Supports two AI services: **ChatGPT** and **Google Gemini** with isolated browser profiles.
- Keeps ChatGPT and Gemini sign-in profiles separate per book and service. The sidebar shows folder progress, the selected profile, the most recently attempted profile, and available quota notices.
- Run images in batches and track progress in `progress.csv`.
- Strict file naming convention for input and output to prevent collisions.
- Continue from a specific image via the `Start from image` field.
- Retry failed images or force rerun a selected image with safe stopping on ambiguous names.
- Job lifecycle management with standard exit codes and automatic batch chaining (see [JOB_COMPLETION.md](JOB_COMPLETION.md)).
- Automatically opens ChatGPT or Gemini through Playwright Chromium with dedicated browser profiles.
- Dedicated Liquid Glass interface with Light, Dark, and System themes; the Tk interface remains only as a compatibility fallback.
- Export log to file (`Export log`) and copy log to clipboard (`Copy log`).
- Helper utilities included: export failures (`export_failed.py`), copy failed images for retry (`retry_failed.py`) backed by shared `progress_utils.py`.
- Automated test suite included in `tests/`.
- Supports Windows portable builds and macOS `.app` builds.

## Translate Four Books in Parallel

Open the updated source app or a rebuilt EXE. Select **Book 1–4** in the left sidebar using the mouse or Up/Down and Home/End keys. **Book 1/Book 2** retain their existing settings and data locations. Configure the new **Book 3/Book 4** with their own inputs, outputs and browser profiles, then start each book. Switching books keeps background work running. Stop, continue, retry and automatic batch chaining apply independently.

Output folders must be separate and must not overlap inputs or profiles. All four profile groups, including fallback accounts, must be disjoint. To reuse an older output folder, verify the selected book and click **Confirm existing output** once. This adds `workflow_output.json` without rewriting existing images or `progress.csv`.

Book 1 keeps `app_settings.json`; Books 2–4 store settings under their respective `workflows/book-N/app_settings.json` directories. Each worker receives a separate launch snapshot. Resource locks coordinate current-version processes on the same computer and OS user; they do not coordinate cloud-synced folders across machines or older/external writers. Separate browser profiles do not provide separate service quotas when signed into the same account. Four browsers share the computer's CPU, RAM and network. The legacy Tk shell remains single-session.

Implementation and verification: [Four-workflow verification](docs/FOUR_BOOK_WORKFLOWS_VERIFICATION.vi.md).

## File Naming Convention

To ensure proper ordering and collision-free processing, input images **must** adhere to the following convention:

### 1. Input Images
- **Format:** `<page_number>_<image_index>.<extension>`
- **Supported extensions:** `.jpg`, `.jpeg`, `.png`, `.webp` (case-insensitive).
- **Valid examples:**
  - `26_039.jpg`: Page 26, image #39.
  - `74_100.jpg`: Page 74, image #100.
  - `73_129.png`: Page 73, image #129.
- *Note:* Both the page number and image index must parse as integers.

### 2. Output Images
- Results are automatically normalized to 5 digits with leading zeros and the `VN.png` suffix:  
  `{page_number:05d}_{image_index:05d}VN.png` (e.g. `26_039.jpg` $\rightarrow$ `00026_00039VN.png`, `73_129.jpg` $\rightarrow$ `00073_00129VN.png`).
- This prevents overwriting when a single book page consists of multiple slices. Legacy outputs (e.g. `00073VN.png`) are recognized only when the source folder has exactly one image for that page.

## Workflow

For each image, the app will:

1. Open a new chat (ChatGPT or Google Gemini).
2. Upload the image.
3. Send the prompt `chép lại nguyên văn`.
4. Wait for AI to finish responding.
5. Send the prompt `dịch bản chép lại`.
6. Wait for the translation.
7. Send the prompt `Tạo ảnh với bản dịch`.
8. Download the generated image to the output folder.

For Gemini Web, choose **Google Gemini** on the correct book tab and use its dedicated profile. The current `main` still tries to select **Neon** for each new chat; local experimental builds may use the existing composer instead. Keep all three prompts in the same chat for each image. If the app asks for manual intervention and the expected message already appears, use **Continue after manual action** rather than sending it again. Text-only responses and image placeholders are not valid PNGs. See the [shared system specification](docs/SYSTEM_SPEC.vi.md#8-phân-biệt-phiên-bản-và-tài-liệu-lịch-sử) and [batch recovery guide](.agents/skills/batch-image-recovery/SKILL.md).

Output names include both source numbers to avoid collisions. For example, `73_129.jpg` is saved as `00073_00129VN.png`.
Legacy output names such as `00073VN.png` are reused only when the input has exactly one image for that page; pages with multiple images are processed again under their unique names to avoid treating an ambiguous legacy result as complete.

## Requirements

- Python 3.9 or newer.
- A ChatGPT or Google account signed in through the Playwright browser opened by the app.
- Internet connection.
- Windows or macOS.

## Run From Source

```powershell
python -m pip install -r requirements.txt
python -m playwright install chromium
python app.pyw
```

On Windows, if you use the Python launcher:

```powershell
py -3 -m pip install -r requirements.txt
py -3 -m playwright install chromium
py -3 app.pyw
```

## Build Windows Portable App

```powershell
powershell -ExecutionPolicy Bypass -File .\build_portable.ps1
```

Or run:

```powershell
.\build_portable.bat
```

Each build creates a new directory. See the end of the build log for its exact path.

```text
dist\<build-id>\Free-of-Charges-Books-Translator\
```

Distribute the whole `Free-of-Charges-Books-Translator` folder, not only the `.exe` file.

## Build macOS App

Run on a Mac:

```bash
python3 -m venv .venv
source .venv/bin/activate
chmod +x build_macos.sh
./build_macos.sh
```

Or double-click:

```text
build_macos.command
```

When building from a source clone on macOS, run this once before double-clicking:

```bash
chmod +x build_macos.command
```

Each build creates a new directory. See the end of the build log for its exact path.

```text
dist/release-<id>/Free-of-Charges-Books-Translator.app
```

If macOS blocks the unsigned/unnotarized app, right-click the app and choose **Open**, or remove quarantine:

```bash
xattr -dr com.apple.quarantine "dist/release-<id>/Free-of-Charges-Books-Translator.app"
```

## Private Data and Files Not To Commit

Do not commit or publish these files/folders:

- `chatgpt_auto_profile`
- `gemini_auto_profile`
- `images`
- `images_vn`
- `app_settings.json`
- `progress.csv`
- personal output/build folders

Each user should keep their own ChatGPT profile, image folders, and local settings.

## Public Repository and Contributions

- License: see [LICENSE](LICENSE).
- Contribution guide: see [CONTRIBUTING.md](CONTRIBUTING.md).
- Security and sensitive-data reporting: see [SECURITY.md](SECURITY.md).
- Before publishing a public release: see [RELEASE_CHECKLIST.md](RELEASE_CHECKLIST.md).
- Job completion specifications: see [JOB_COMPLETION.md](JOB_COMPLETION.md).

When opening an issue, do not post cookies, ChatGPT sessions, browser profiles, private images, logs with personal paths, or book/comic content you do not have permission to share.

## macOS Notes

On macOS, settings and the default browser profile are stored in:

```text
~/Library/Application Support/Batch-WebAI-translator/
```

Existing installs with `~/Library/Application Support/ChatGPT Batch Translator/` automatically keep using the legacy folder so current settings and workflows stay intact.

Some folders, such as Desktop, Documents, or Downloads, may require permissions in:

```text
System Settings > Privacy & Security > Files and Folders
```
