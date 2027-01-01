# Local WinRT toast. Standard input contains only fixed messages and opaque IDs.
# Prints 'toast' or 'window' once the notice is handed over. The caller waits for that line only.
$ErrorActionPreference = 'Stop'
$appId = '{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe'
$null = [Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType=WindowsRuntime]
$null = [Windows.UI.Notifications.ToastNotification, Windows.UI.Notifications, ContentType=WindowsRuntime]
$null = [Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType=WindowsRuntime]
$notifier = [Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($appId)
$notices = [Console]::In.ReadToEnd() | ConvertFrom-Json
if ([string]$notifier.Setting -ne 'Enabled') {
    # The account has toasts turned off. That choice stays. Show our own small window, which
    # never takes focus from the user's typing and closes before the next reminder is due.
    Add-Type -AssemblyName PresentationFramework
    $text = New-Object Windows.Controls.TextBlock
    $text.Text = ($notices | ForEach-Object { "$($_.title)`n$($_.body)" }) -join "`n`n"
    $text.TextWrapping = 'Wrap'
    $text.Margin = '14'
    $window = New-Object Windows.Window
    $window.Title = 'Agent needs attention'
    $window.Content = $text
    $window.Width = 400
    $window.SizeToContent = 'Height'
    $window.WindowStyle = 'ToolWindow'
    $window.ResizeMode = 'NoResize'
    $window.Topmost = $true
    $window.ShowActivated = $false
    $window.ShowInTaskbar = $true
    $window.WindowStartupLocation = 'Manual'
    $window.Add_ContentRendered({
        $area = [Windows.SystemParameters]::WorkArea
        $window.Left = $area.Right - $window.ActualWidth - 12
        $window.Top = $area.Bottom - $window.ActualHeight - 12
        [Media.SystemSounds]::Exclamation.Play()
        [Console]::Out.WriteLine('window')
        [Console]::Out.Flush()
    })
    $timer = New-Object Windows.Threading.DispatcherTimer
    $timer.Interval = [TimeSpan]::FromSeconds(110)
    $timer.Add_Tick({ $timer.Stop(); $window.Close() })
    $timer.Start()
    $null = $window.ShowDialog()
    exit 0
}
foreach ($notice in $notices) {
    $document = New-Object Windows.Data.Xml.Dom.XmlDocument
    $document.LoadXml('<toast><visual><binding template="ToastGeneric"><text/><text/></binding></visual></toast>')
    $nodes = $document.GetElementsByTagName('text')
    $null = $nodes.Item(0).AppendChild($document.CreateTextNode([string]$notice.title))
    $null = $nodes.Item(1).AppendChild($document.CreateTextNode([string]$notice.body))
    $toast = [Windows.UI.Notifications.ToastNotification]::new($document)
    $toast.Tag = $notice.tag
    $toast.Group = 'AgentWorkflows'
    $toast.ExpirationTime = [DateTimeOffset]::Now.AddMinutes(10)
    $notifier.Show($toast)
}
[Console]::Out.WriteLine('toast')
