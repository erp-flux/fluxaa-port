# FLUXAA Port — codes « envoyés par courriel » de l'installation locale de démonstration (version 1.9).
# L'installation locale n'envoie aucun courriel : elle les écrit dans le journal du service web. Ce fichier y
# relit le dernier code de vérification adressé à chaque compte depuis onze minutes (un code vaut dix minutes),
# pour la connexion « Recevoir plutôt un code par courriel ».
# Chargé par codes.ps1 : s'il manque ou échoue, les codes de l'application d'authentification restent affichés.
# Windows PowerShell 5.1. Encodage du fichier : UTF-8 avec BOM.

$script:CourrielsCodes = $null
$script:CourrielsLus = [DateTime]::MinValue

# Dernier code envoyé à chaque adresse (dictionnaire adresse -> code), lu dans le journal du service web.
function Get-CodesCourriel {
    $codes = New-Object System.Collections.Specialized.OrderedDictionary
    if (-not (Test-InstallationLocale)) { return $codes }
    if (-not $script:Docker) { $script:Docker = Find-Docker }
    if (-not $script:Docker) { return $codes }
    Push-Location $script:Deploy
    try {
        $lignes = Invoke-ComposeCapture @('logs', '--no-color', '--since', '11m', 'web')
        $adresse = $null
        foreach ($ligne in $lignes) {
            if ($ligne -match 'To: (\S+@\S+)\s*$') {
                $adresse = $Matches[1]
            } elseif ($adresse -and ($ligne -match '(?:code de v\S+rification est|verification code is) (\d{6})\b')) {
                $code = $Matches[1]
                if ($codes.Contains($adresse)) { $codes.Remove($adresse) }
                $codes.Add($adresse, $code)
                $adresse = $null
            }
        }
    } catch {
    } finally {
        Pop-Location
    }
    return $codes
}

# Affiche ces codes sous ceux de l'application ; le journal est relu au plus toutes les cinq secondes.
function Write-CodesCourriel {
    if (((Get-Date) - $script:CourrielsLus).TotalSeconds -ge 5) {
        $script:CourrielsLus = Get-Date
        $script:CourrielsCodes = Get-CodesCourriel
    }
    Write-Host ''
    if ($script:CourrielsCodes -and ($script:CourrielsCodes.Count -gt 0)) {
        Write-Host "  Codes envoyés par courriel depuis dix minutes (lien « Recevoir plutôt un code par courriel »)" -ForegroundColor Cyan
        foreach ($adresse in @($script:CourrielsCodes.Keys)) {
            Write-Host ('  {0,-48}{1}' -f $adresse, $script:CourrielsCodes[$adresse])
        }
    } else {
        Write-Host "  Code demandé par courriel à la connexion ? Il s'affichera ici quelques secondes après :" -ForegroundColor DarkGray
        Write-Host "  cette installation locale n'envoie aucun courriel, elle les écrit dans son journal." -ForegroundColor DarkGray
    }
}
