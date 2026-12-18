function Invoke-KlingFromInput {
    [CmdletBinding()]
    param(
        [string]$PromptText,
        [string]$TranscriptPath,
        [int]$Duration = 15,
        [string]$RefImage,
        [string]$RegisterMp4,
        [switch]$Execute
    )

    $bridgePath = "E:\Salma_AI_OS\kling_bridge.py"
    if (-not (Test-Path -LiteralPath $bridgePath)) {
        throw "kling_bridge.py not found in E:\Salma_AI_OS"
    }

    $finalPrompt = ""
    if ($TranscriptPath) {
        if (-not (Test-Path -LiteralPath $TranscriptPath)) {
            throw "Transcript file not found: $TranscriptPath"
        }
        $rawText = [System.IO.File]::ReadAllText($TranscriptPath, [System.Text.UTF8Encoding]::new($false))
        $cleaned = ($rawText -replace '(?m)^\d+\s*$', '' -replace '(?m)^.*-->.*$', '') -replace '\s+', ' '
        $finalPrompt = $cleaned.Trim()
    } else {
        $finalPrompt = ($PromptText -replace '\s+', ' ').Trim()
    }

    if ([string]::IsNullOrWhiteSpace($finalPrompt)) {
        throw "Provide a non-empty -PromptText or -TranscriptPath."
    }

    $clampedDuration = [Math]::Max(1, [Math]::Min($Duration, 45))
    $bridgeArgs = @($bridgePath, "--prompt", $finalPrompt, "--duration", $clampedDuration)
    if ($RefImage)      { $bridgeArgs += @("--ref-image", $RefImage) }
    if ($RegisterMp4) { $bridgeArgs += @("--register-mp4", $RegisterMp4) }
    if ($Execute)     { $bridgeArgs += "--execute" }

    python @bridgeArgs
}