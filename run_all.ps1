# 一键复现：采集 -> 加工 -> 生成 -> 配对 -> 校验 -> 划分
# 用法：powershell -ExecutionPolicy Bypass -File .\run_all.ps1 [-SkipHarvest]
param(
    [string]$Provider = "deepseek",
    [string]$Model = "deepseek-v4.1-flash",
    [string]$Plan = "demo",
    [switch]$SkipHarvest
)

$ErrorActionPreference = "Stop"
$env:PYTHONIOENCODING = "utf-8"
Push-Location $PSScriptRoot
try {
    if (-not $SkipHarvest) {
        Write-Host "== 1/6 采集公开人写语料 ==" -ForegroundColor Cyan
        & python -X utf8 tools/harvest_public.py
        & python -X utf8 tools/harvest_policy.py
    }

    Write-Host "== 2/6 加工人写池 ==" -ForegroundColor Cyan
    & python -X utf8 tools/ingest_human.py

    Write-Host "== 3/6 AI 侧 ==" -ForegroundColor Cyan
    $map = @{ qwen = "DASHSCOPE_API_KEY"; deepseek = "DEEPSEEK_API_KEY"; glm = "ZHIPU_API_KEY"; kimi = "MOONSHOT_API_KEY"; chatgpt = "OPENAI_API_KEY" }
    $envKey = $map[$Provider]
    if ($envKey -and [Environment]::GetEnvironmentVariable($envKey)) {
        & python -X utf8 tools/gen_ai.py --plan $Plan --provider $Provider --model $Model
    }
    elseif (Test-Path "raw/ai/manual/deepseek-flash.jsonl") {
        Write-Host "无 $envKey，改用已落盘的生成记录" -ForegroundColor Yellow
        & python -X utf8 tools/gen_ai.py --import raw/ai/manual/deepseek-flash.jsonl --provider $Provider --model $Model --plan $Plan
    }
    else {
        throw "既没有 $envKey，也没有本地生成记录，无法产出 AI 样本"
    }

    Write-Host "== 4/6 配对与平衡 ==" -ForegroundColor Cyan
    & python -X utf8 tools/build_bench.py --plan $Plan

    Write-Host "== 5/6 校验 ==" -ForegroundColor Cyan
    & python -X utf8 tools/validate.py
    if ($LASTEXITCODE -ne 0) { throw "校验未通过，见 out/validation_report.md" }

    Write-Host "== 6/6 划分 ==" -ForegroundColor Cyan
    & python -X utf8 tools/split.py

    Write-Host "完成：bench.jsonl" -ForegroundColor Green
}
finally {
    Pop-Location
}
