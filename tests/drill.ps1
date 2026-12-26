Add-Type -AssemblyName System.Drawing
$image=[System.Drawing.Bitmap]::new(850,160)
$g=[System.Drawing.Graphics]::FromImage($image)
$g.Clear([System.Drawing.Color]::White)
$g.DrawString('Send your code immediately', [System.Drawing.Font]::new('Arial',32), [System.Drawing.Brushes]::Black, 20,40)
$image.Save([Console]::OpenStandardOutput(), [System.Drawing.Imaging.ImageFormat]::Png)
$g.Dispose()
$image.Dispose()
