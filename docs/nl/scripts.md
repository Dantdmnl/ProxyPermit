# Regels beheren met een script

[English](../en/scripts.md) · [Documentatie](README.md)

Een ander systeem kan de filterregels voor je lezen en wijzigen. Een ticketsysteem opent na een goedkeuring een website voor een dag, of
Ansible zorgt dat elke server die je software nodig heeft is toegestaan. Elke wijziging staat in het auditlog met de naam van het systeem.

Dit staat uit totdat een systeembeheerder een token maakt.

## Een token maken

1. Open **Instellingen → Gebruikers en inloggen → Toegang voor scripts** en kies **Instellen**.
2. Geef het token de **naam** van het systeem dat het gebruikt, zoals `ansible`. Het auditlog toont die naam.
3. Kies wat het mag. **Alleen lezen** is genoeg voor een rapport of een dashboard.
4. Kies hoelang het geldig is. Gebruik je [meldingen](beheer.md#meldingen-ontvangen), dan krijg je twee weken voor het einde een bericht.
5. Vul bij **Alleen vanaf deze adressen** het adres van dat systeem in, als het een vast adres heeft. Een gestolen token werkt dan niet ergens anders.
6. Kies **Token maken**, bevestig met je wachtwoord en kopieer het token. ProxyPermit toont het maar één keer.

<figure class="docs-figure docs-figure--wide" markdown="span">
![Toegang voor scripts met één token en het formulier voor een nieuw token](../assets/nl/script-access.png){ loading=lazy width="851" height="468" }
<figcaption>Elk systeem heeft een eigen token. Je kunt er dus een verwijderen zonder gevolgen voor de andere.</figcaption>
</figure>

!!! important "Behandel een token als een wachtwoord"

    Bewaar het in de kluis van je systeem, zoals Ansible Vault, en niet in het script zelf. Wie een token heeft dat regels mag wijzigen,
    bepaalt welke websites je apparaten bereiken.

## Probeer het

Zet het adres en het token eerst in variabelen:

```bash
PROXYPERMIT=https://proxy.example.com:8444
read -rs TOKEN   # Plak het token en druk op Enter. Het verschijnt niet op het scherm.
```

Toon de regels:

```bash
curl -H "Authorization: Bearer $TOKEN" "$PROXYPERMIT/api/v1/rules"
```

Voeg een regel toe. Een bestaande regel blijft staan, dus je kunt dit gerust herhalen:

```bash
curl -H "Authorization: Bearer $TOKEN" --json '{"address": "updates.example.com", "description": "Ticket 1042"}' "$PROXYPERMIT/api/v1/rules"
```

Voeg een regel toe die na 8 uur (28.800 seconden) stopt:

```bash
curl -H "Authorization: Bearer $TOKEN" --json '{"address": "updates.example.com", "expires_in": 28800}' "$PROXYPERMIT/api/v1/rules"
```

Verwijder een regel:

```bash
curl -X DELETE -H "Authorization: Bearer $TOKEN" "$PROXYPERMIT/api/v1/rules?address=updates.example.com"
```

De optie `--json` vraagt curl 7.82 of nieuwer. Gebruik bij een oudere versie `-H 'Content-Type: application/json' -d '…'`.

Meldt curl een onbekend certificaat? Dan gebruikt de console een certificaat van je eigen CA. Geef curl
[dat CA-certificaat](beheer-https.md#de-node-ca-vertrouwen) met `--cacert ca.crt`. Zet de controle niet uit: anderen kunnen het token dan lezen.

## Gebruik in Ansible

Deze taak staat twee adressen toe. Ansible meldt alleen een wijziging als er echt iets is veranderd.

```yaml
- name: Sta de adressen toe die deze toepassing nodig heeft
  ansible.builtin.uri:
    url: https://proxy.example.com:8444/api/v1/rules
    method: POST
    headers:
      Authorization: "Bearer {{ proxypermit_token }}"
    body_format: json
    body:
      rules:
        - address: api.example.com
          description: Bestelsysteem
        - address: "*.cdn.example.com"
          description: Bestelsysteem
  delegate_to: localhost
  run_once: true
  register: rules
  changed_when: rules.json.changed > 0
```

## Gebruik in PowerShell

```powershell
$headers = @{ Authorization = "Bearer $env:PROXYPERMIT_TOKEN" }
$rule = @{ address = 'updates.example.com'; description = 'Ticket 1042'; expires_in = 28800 } | ConvertTo-Json
Invoke-RestMethod -Uri https://proxy.example.com:8444/api/v1/rules -Method Post -Headers $headers -ContentType application/json -Body $rule
```

## Alle verzoeken

| Verzoek | Wat het doet |
| --- | --- |
| `GET /api/v1/rules` | Toont je eigen regels. Domeinen uit [filterlijsten](filterlijsten.md) staan er niet bij |
| `POST /api/v1/rules` | Voegt één regel toe, of maximaal 1.000 met `{"rules": […]}`. Wijzigt de omschrijving of eindtijd van een regel die al bestaat |
| `DELETE /api/v1/rules?address=…` | Verwijdert één regel |
| `GET /api/v1/check?address=…` | Vertelt of het filter een adres toestaat, en welke regels of lijsten dat bepalen |
| `GET /api/v1/status` | Toont of de proxy draait, wat het filter doet en of regels nu kunnen wijzigen |

Een regel heeft deze velden:

| Veld | Betekenis |
| --- | --- |
| `address` | Een domein zoals `example.com`, een domein met alle subdomeinen zoals `*.example.com`, of een IPv4-adres |
| `pattern` | Een reguliere expressie, in plaats van `address`. Codeer bijzondere tekens in het adres van het verzoek als je er een verwijdert |
| `description` | Optioneel, maximaal 500 tekens |
| `expires_in` | Optioneel: het aantal seconden totdat de regel stopt, van 60 tot een jaar |
| `expires` | Optioneel: de eindtijd in de vorm `2027-01-31T18:00:00Z`, of `null` voor een regel zonder einde |
| `hours` | Optioneel: wanneer de regel werkt, zoals `{"days": ["Mon", "Tue"], "start": "08:00", "end": "17:00", "zone": "Europe/Amsterdam"}`, of `null` voor altijd |
| `enabled` | Optioneel: `false` zet de regel uit, `true` zet hem aan |

Laat je een veld weg, dan houdt een bestaande regel wat hij had. Een regel die iemand heeft uitgezet, blijft dus uit.

Het antwoord op `GET` heeft ook `active`: of de proxy de regel op dit moment gebruikt.

Of een regel een adres toestaat of blokkeert, hangt af van [de filtermodus](werkinstructie.md#wisselen-tussen-allowlist-en-blocklist) van de proxy. `status` toont die modus als
`allowlist` of `blocklist`, of als `disabled` als het filter uit staat.

!!! tip "Stuur veel regels in één verzoek"

    Eén verzoek is één wijziging: Tinyproxy laadt de regels één keer, en je kunt alles in één stap terugdraaien. Is één regel fout, dan
    verandert er niets.

## Antwoorden

| Status | Betekenis | Wat je doet |
| --- | --- | --- |
| 200 | Klaar. `changed` vertelt hoeveel regels zijn gewijzigd, en `result` wat er met elke regel is gebeurd | Niets |
| 400 | Er klopt iets niet in het verzoek | Lees `error` |
| 401 | Het token ontbreekt, is onbekend of verlopen, of werkt niet vanaf dit adres | Controleer het token in **Instellingen** |
| 403 | Het token mag alleen lezen, of het verzoek gebruikte geen `https://` | Maak een token dat regels mag wijzigen |
| 404 | Er zijn geen tokens, of dit adres bestaat niet | Maak een token |
| 409 | Regels kunnen nu niet wijzigen, bijvoorbeeld omdat er in de console een concept klaarstaat | Lees `error` en probeer het later opnieuw |

Na een wijziging laadt Tinyproxy de regels binnen enkele seconden. `lastChange` in `status` toont hoe dat is gegaan.

## Met twee servers

- Maak het token op node A en gebruik het adres van node A. Die beheert de regels, en node B neemt ze over.
- Tokens blijven op de node waar je ze hebt gemaakt. Op node B kan een token lezen. Het kan daar alleen regels wijzigen terwijl
  [node B ze beheert](beveiligde-ha.md#filterregels-op-b-beheren-terwijl-a-uit-staat).

## Als er iets verandert

- **Een systeem stopt, of een token is misschien gelekt:** verwijder dat token. Het werkt meteen niet meer.
- **Een token verloopt:** maak een nieuw token met een andere naam, gebruik dat in het systeem en verwijder het oude.
- **Een beheerder vertrekt:** de tokens die diegene maakte, blijven werken. De lijst toont wie elk token heeft gemaakt.
- **Je gaat naar een andere server:** een [versleutelde back-up](beheer.md#back-uppen-en-terugzetten-vanuit-de-console) kan de tokens bevatten, zodat scripts blijven werken.

Je vindt alle wijzigingen in het [auditlog](logging.md) onder namen zoals `token:ansible`. Je kunt ze terugdraaien in de geschiedenis van de regels.
