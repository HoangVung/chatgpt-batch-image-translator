# Hướng dẫn tác nhân AI trong repo

## Free-of-Charges-Books-Translator

- Bắt đầu từ [Đặc tả hệ thống dùng chung](docs/SYSTEM_SPEC.vi.md) để nắm chức năng và giao diện, kiến trúc, dữ liệu, vận hành, bố cục và đóng gói. Đối chiếu code theo SHA của checkout trước khi sửa; các tài liệu kế hoạch cũ không phải đặc tả phiên bản đang chạy.
- Khi dịch trọn cuốn hoặc làm một khâu từ PDF đến PDF Việt, đọc [skill dich-sach](.agents/skills/dich-sach/SKILL.md): tách ảnh, dịch theo lô, kiểm đủ từng trang và xuất PDF bằng Vung PDF Tools.
- Khi cần theo dõi lô dịch ảnh, xử lý Gemini bị treo/mất lượt hoặc chạy tiếp sau lỗi, đọc [skill Batch Image Recovery](.agents/skills/batch-image-recovery/SKILL.md) trước khi thao tác. Đây là Markdown thường: tác nhân không tự nạp skill vẫn có thể mở trực tiếp.
- Khi cần hiểu phạm vi job, ảnh hoàn tất và cơ chế tự chạy batch, xem [JOB_COMPLETION.md](JOB_COMPLETION.md).
- Khi cần chọn test, dùng [hướng dẫn kiểm chứng](docs/VERIFICATION_GUIDE.vi.md) riêng.
