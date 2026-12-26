param([string]$jobPath)
# Adds / refills a month column on the User Estimation workbook through Excel (see userest.py).
$ErrorActionPreference = "Stop"
$job = Get-Content -Raw -Encoding UTF8 $jobPath | ConvertFrom-Json
$yellow = 10092543      # RGB(255,255,153): carried forward, needs the analyst's eye
$green = 14348258       # RGB(226,239,218): filled from a player Output
$xl = $null; $res = @{ ok = $false }
function ColLetter($ws, $c) { return ($ws.Cells(1, $c).Address($false, $false)) -replace '\d+', '' }
try {
    $xl = New-Object -ComObject Excel.Application
    $xl.Visible = $false
    $xl.DisplayAlerts = $false
    $wb = $xl.Workbooks.Open($job.src, 0)
    $ws = $wb.Worksheets.Item($job.sheet)
    $col = [int]$job.col; $last = [int]$job.last_col; $hr = [int]$job.header_row
    $lastRow = $ws.UsedRange.Row + $ws.UsedRange.Rows.Count - 1
    $slots = 0
    if ($job.mode -eq "insert") {
        [void]$ws.Columns($col).Insert(-4161)                       # shift right: formulas elsewhere follow
        [void]$ws.Columns($last).Copy($ws.Columns($col))            # the previous month's formulas and formats
        $ws.Columns($col).ColumnWidth = $ws.Columns($last).ColumnWidth
        $ws.Cells($hr, $col).Value2 = $job.label
        foreach ($r in $job.carry_rows) { $ws.Cells([int]$r, $col).Interior.Color = $yellow }
        foreach ($r in $job.blank_rows) { [void]$ws.Cells([int]$r, $col).ClearContents() }   # no Output: left blank
    }
    foreach ($c in $job.cells) {
        $cell = $ws.Cells([int]$c.row, $col)
        $cell.Value2 = [double]$c.value
        $cell.Interior.Color = $green
    }
    if ($job.mode -eq "insert") {
        # the rolling "<Mon> MoM" / "<Mon> YoY" columns to the right: point them at the new month
        $n = ColLetter $ws $col; $p = ColLetter $ws ($col - 1); $y = ColLetter $ws ($col - 12)
        $yh = [string]$ws.Cells($hr, $col - 12).Value2
        $maxc = $ws.UsedRange.Column + $ws.UsedRange.Columns.Count - 1
        for ($c = $col + 1; $c -le $maxc; $c++) {
            $h = ([string]$ws.Cells($hr, $c).Value2).Trim()
            $kind = $null
            if ($h -eq "$($job.mon) MoM") { $kind = "mom" }
            elseif ($h -eq "$($job.mon) YoY" -and $yh -like "$($job.mon)*") { $kind = "yoy" }
            if (-not $kind) { continue }
            for ($r = $hr + 1; $r -le $lastRow; $r++) {
                $cell = $ws.Cells($r, $c)
                if (-not $cell.HasFormula) { continue }
                if ($kind -eq "mom") { $cell.Formula = "=IFERROR($n$r/$p$r-1,`"`")" }
                else { $cell.Formula = "=IFERROR($n$r/$y$r-1,`"`")" }
                $slots++
            }
        }
    }
    $xl.CalculateFull()
    $wb.SaveAs($job.dst, 51)
    $wb.Close($false)
    $res = @{ ok = $true; growth_cells = $slots }
}
catch { $res = @{ ok = $false; error = $_.Exception.Message } }
finally { if ($xl) { $xl.Quit(); [void][Runtime.InteropServices.Marshal]::ReleaseComObject($xl) } }
Write-Output ($res | ConvertTo-Json -Compress)
