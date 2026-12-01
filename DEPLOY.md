# Deploy (Fly.io, khu vực Singapore)

**Đang chạy:** https://moni-merchant-d4aa9a.fly.dev (app `moni-merchant-d4aa9a`, 1 máy 1GB RAM, volume `moni_data` 1GB). Từ 01/12 chạy nhánh `feat/so-no-tich-hop` (bản tích hợp với main của partner), DB `/data/moni_v2.db`; DB cũ `/data/moni.db` giữ nguyên. Cập nhật: `fly deploy --ha=false`.

Vì sao Fly: cần **1 tiến trình chạy liên tục** (WebSocket, giới hạn tần suất trong bộ nhớ) và **ổ lưu bền** cho SQLite.
Vercel/Cloudflare kiểu serverless không giữ được WebSocket và file DB. `fly.toml` đã cấu hình: máy không ngủ, HTTPS, kiểm tra `/healthz`.

## Lần đầu (khoảng 10 phút)

```bash
brew install flyctl
fly auth login                          # mở trình duyệt; Fly yêu cầu thẻ để chống lạm dụng
fly launch --no-deploy --copy-config    # dùng fly.toml có sẵn; trả lời "No" khi hỏi tạo Postgres/Redis
fly volumes create moni_data --region sin --size 1
# Bí mật: đặt trên Fly, KHÔNG nằm trong image (.dockerignore đã loại .env)
fly secrets set JWT_SECRET_KEY="$(python3 -c 'import secrets;print(secrets.token_urlsafe(48))')"
fly secrets set SONO_LLM_API_KEY="<key Gemini>" SONO_COLLECT_KEY="<mã thu>"
fly deploy
fly open /thu-cau
```

## Kiểm tra sau deploy
- `https://<app>.fly.dev/healthz` trả `"environment":"production"`.
- `/sono` tự tạo phiên demo; bấm "Làm lại từ đầu" ra phiên mới.
- `/thu-cau` trên điện thoại Android: giữ mic nói thử một câu, lưu, bấm "Gửi lên máy chủ".
- Xuất câu đã thu: `curl -H "X-Collect-Key: <mã thu>" https://<app>.fly.dev/api/v1/sono/samples/export > field.json`

## Lưu ý
- Chỉ chạy **1 máy**. Không `fly scale count 2` (WebSocket và giới hạn tần suất đang ở bộ nhớ tiến trình).
- Dữ liệu ở volume `moni_data`. Sao lưu: `fly ssh sftp get /data/moni.db`.
- Ngày chấm chung kết (chung Wi-Fi): `fly secrets set SONO_DEMO_SESSIONS_PER_HOUR=200`.
