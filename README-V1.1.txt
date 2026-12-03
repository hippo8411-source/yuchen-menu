V1.1 自動檢查／待審核測試版
只新增 scripts/ 與 .github/workflows/menu-review.yml；不覆蓋原 APP。
GitHub Actions 手動執行 Menu review - V1.1，先選 local，驗證 12 月資料；再選 live，month 填 2026-12，detail_url 留白測公告搜尋，或填官方公告網址測附件下載。
排程每日台灣時間 09:23 左右（GitHub 可能延遲），檢查本月及次月缺少的菜單。只產生 menu-review artifact，不提交、不發布。
審核新月份時核對 PDF 與 JSON 全部餐點，確認 data/index.json 仍包含目前所有月份，再上傳新 JSON、原 PDF、更新後 index.json；不要覆蓋既有月份 JSON。測試用 12 月 artifact 不需上傳。
目前官方網站連線及真實 HTML 未能驗證，必須在 Actions 測試。缺少公告也可能是網頁格式變更。公開 repo 排程可能因 60 天無活動停止。維持既有 Pages 設定及語速。
