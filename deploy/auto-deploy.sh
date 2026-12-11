#!/usr/bin/env bash
# Tự động deploy khi origin/main có commit mới (chạy bởi ecomdata-deploy.timer, user root).
# Bản chạy thật được cài ra ngoài repo: install -m 755 deploy/auto-deploy.sh /usr/local/sbin/ecomdata-auto-deploy
# (để commit lỗi/rollback không làm mất chính script deploy). Sửa file này xong phải cài lại.
# Quy trình: fetch → fast-forward → uv sync → pytest → build frontend (thư mục tạm, đổi chỗ khi xong)
#            → restart API → kiểm tra health. Lỗi ở bất kỳ bước nào → quay về commit cũ.
set -Eeuo pipefail

APP=/var/www/EcomData
BRANCH=main
SERVICE=ecomdata-api
export UV_PYTHON_INSTALL_DIR=/opt/uv-python
export PATH=/usr/local/bin:/usr/bin:/bin
export GIT_SSH_COMMAND="ssh -o BatchMode=yes"

exec 9>/run/ecomdata-deploy.lock
flock -n 9 || { echo "deploy khác đang chạy, bỏ qua"; exit 0; }

cd "$APP"
git() { command git -c safe.directory="$APP" "$@"; }

git fetch -q origin "$BRANCH"
PREV=$(git rev-parse HEAD)
NEW=$(git rev-parse "origin/$BRANCH")
[ "$PREV" = "$NEW" ] && exit 0

if [ "$(git rev-parse --abbrev-ref HEAD)" != "$BRANCH" ]; then
  echo "LỖI: đang ở nhánh $(git rev-parse --abbrev-ref HEAD), không phải $BRANCH — bỏ qua deploy"; exit 1
fi
if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
  echo "LỖI: có file sửa tay chưa commit trên server — bỏ qua deploy để không ghi đè:"
  git status --short --untracked-files=no; exit 1
fi

echo "deploy $PREV -> $NEW"
git log --oneline "$PREV..$NEW" | head -20
CHANGED=$(git diff --name-only "$PREV" "$NEW")

rollback() {
  echo "ROLLBACK về $PREV"
  git reset -q --hard "$PREV"
  (cd backend && uv sync --frozen -q) || true
  chown -R ecomdata:ecomdata "$APP"
  systemctl restart "$SERVICE" || true
  rm -rf "$APP/frontend/dist.new"
}
trap 'echo "LỖI ở dòng $LINENO"; rollback; exit 1' ERR

git merge -q --ff-only "origin/$BRANCH"

# ---- backend
(cd backend && uv sync --frozen -q)
TEST_ARGS=(-q -p no:cacheprovider)
[ -f data/plan_2026-12.json ] || TEST_ARGS+=(--ignore=tests/test_health_security.py)  # cần data/ riêng của shop
(cd backend && timeout 600 uv run --frozen pytest "${TEST_ARGS[@]}")

# ---- frontend (chỉ khi frontend đổi); build ra thư mục tạm để site không trống trong lúc build
if grep -q '^frontend/' <<<"$CHANGED"; then
  cd frontend
  if grep -qE '^frontend/(package\.json|package-lock\.json)$' <<<"$CHANGED" || [ ! -d node_modules ]; then
    npm ci --no-audit --no-fund --loglevel=error
  fi
  ./node_modules/.bin/tsc -b
  ./node_modules/.bin/vite build --outDir dist.new --emptyOutDir --logLevel warn
  rm -rf dist.old; [ -d dist ] && mv dist dist.old; mv dist.new dist; rm -rf dist.old
  cd "$APP"
fi

# ---- restart + health check
chown -R ecomdata:ecomdata "$APP"
systemctl restart "$SERVICE"
for i in $(seq 1 30); do
  code=$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8000/api/auth/me || true)
  [ "$code" = "401" ] && break
  sleep 2
done
[ "$code" = "401" ] || { echo "API không phản hồi sau restart (HTTP $code)"; false; }

trap - ERR
echo "deploy OK: $(git log --oneline -1)"
