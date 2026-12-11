# Hướng dẫn tác nhân AI trong repo

## Batch-WebAI-translator

- Bắt đầu từ [Đặc tả hệ thống dùng chung](docs/SYSTEM_SPEC.vi.md) để nắm chức năng và giao diện, kiến trúc, dữ liệu, vận hành, bố cục và đóng gói. Đối chiếu code theo SHA của checkout trước khi sửa; các tài liệu kế hoạch cũ không phải đặc tả phiên bản đang chạy.
- Khi cần theo dõi lô dịch ảnh, xử lý Gemini bị treo/mất lượt hoặc chạy tiếp sau lỗi, đọc [skill Batch Image Recovery](.agents/skills/batch-image-recovery/SKILL.md) trước khi thao tác. Đây là Markdown thường: tác nhân không tự nạp skill vẫn có thể mở trực tiếp.
- Khi cần hiểu phạm vi job, ảnh hoàn tất và cơ chế tự chạy batch, xem [JOB_COMPLETION.md](JOB_COMPLETION.md).
- Khi cần chọn test, dùng [hướng dẫn kiểm chứng](docs/VERIFICATION_GUIDE.vi.md) riêng.
