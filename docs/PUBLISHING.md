# 发布到 GitHub

本目录已经是完整 Git 仓库（`main` 分支，2 次提交）。下面三种方式任选其一。

## 方式 A：用 Personal Access Token 推（最快）

1. 打开 https://github.com/settings/tokens ，生成一个 **classic** token，勾选 `repo` 权限
   （或 fine-grained token，选中目标仓库的 Contents: Read and write）。
2. 在本目录执行：

```powershell
$env:GH_TOKEN = "ghp_xxxxxxxxxxxxxxxx"
$repo = "TokenBurner"
$user = "<你的GitHub用户名>"

$body = @{ name = $repo; private = $false; description = "Windows 桌面端 API 额度消耗 / 压测工具" } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri "https://api.github.com/user/repos" `
  -Headers @{ Authorization = "Bearer $env:GH_TOKEN"; "User-Agent" = "TokenBurner" } `
  -Body $body -ContentType "application/json"

git remote add origin "https://github.com/$user/$repo.git"
git push -u origin main
```

推送时用户名填 GitHub 用户名，密码处粘贴 **token**（不是账号密码）。

## 方式 B：网页先建空仓库，再 push

1. GitHub → New repository，命名 `TokenBurner`，**不要**勾选 README / .gitignore / license（保持空仓库）。
2. 执行：

```powershell
git remote add origin https://github.com/<用户名>/TokenBurner.git
git push -u origin main
```

## 方式 C：只交付离线包

把 `release\TokenBurner-v1.1.0-repo.bundle` 拷到任意机器：

```powershell
git clone TokenBurner-v1.1.0-repo.bundle TokenBurner
cd TokenBurner
git remote add origin https://github.com/<用户名>/TokenBurner.git
git push -u origin main
```

## 建 Release（上传 exe）

仓库推上去后，用 token 一条命令建 release 并传附件：

```powershell
$tag = "v1.1.0"
$body = @{
  tag_name = $tag
  name     = "TokenBurner v1.1.0"
  body     = (Get-Content -Raw -Encoding utf8 "release\RELEASE_NOTES-v1.1.0.md")
  draft    = $false
} | ConvertTo-Json

$rel = Invoke-RestMethod -Method Post `
  -Uri "https://api.github.com/repos/$user/$repo/releases" `
  -Headers @{ Authorization = "Bearer $env:GH_TOKEN"; "User-Agent" = "TokenBurner" } `
  -Body $body -ContentType "application/json"

foreach ($f in @("TokenBurner-v1.1.0-win64.zip","TokenBurner-v1.1.0-source.zip")) {
  $p = (Resolve-Path "release\$f").Path
  $upload = $rel.upload_url -replace '\{.*$',''
  Invoke-RestMethod -Method Post -Uri "$upload?name=$f" `
    -Headers @{ Authorization = "Bearer $env:GH_TOKEN"; "User-Agent" = "TokenBurner" } `
    -ContentType "application/zip" -InFile $p
}
```

也可以直接在网页 Releases → Draft a new release 手动拖文件。

## 发布前检查清单

- [ ] `git status` 干净
- [ ] `python run_tests.py` 74 项全绿
- [ ] 仓库里没有 `config.json` / `.env` / 真实 Key（`.gitignore` 已覆盖）
- [ ] `LICENSE` 年份与署名改成你想要的（当前是 `2026 TokenBurner contributors`）
- [ ] 如需改作者身份：`git config user.name/user.email` 后 `git commit --amend --reset-author`
- [ ] 想换仓库名/描述，同步改 README 里的链接
