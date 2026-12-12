# CyberDJs Room 0.4 · jeden VPS, dvě identity

Pracovní kandidát. Do GitHubu ani na VPS se nic nezapsalo. Inventura a piloti jsou záměrně oddělení. Agent nemá oprávnění volat inventuru. Oba patche jsou vůči stromu CyberCore, pilot je nový adresář bez importu do produkčního balíčku.

## 1 / Architektura

```mermaid
flowchart TB
 Z["Soukromý kanál Zulip · REST"]
 subgraph H["tasks.cyberdjs.org · návrh"]
 subgraph A["room-a"]
 MA["MCP stdio A"] <--> WA["Worker A · účet Zulip A"]
 WA <--> SA[("SQLite A · obnova")]
 WA <--> LA["Klient modelu A"]
 end
 subgraph B["room-b"]
 MB["MCP stdio B"] <--> WB["Worker B · účet Zulip B"]
 WB <--> SB[("SQLite B · obnova")]
 WB <--> LB["Klient modelu B"]
 end
 I["CyberCore · system.inventory v2"]
 end
 WA <--> Z
 WB <--> Z
 I -.-> U["Pouze stav 6 služeb a původní metriky"]
```

Stav všech nových uzlů je lokální implementace. REST, poskytovatel modelu a systemd byly v testech simulované. Předchozí kontrola VPS potvrdila pouze Remote Desktop Commander. MCP nabízí lokální ask a answer. Transport běží v samostatném procesu i bez otevřeného chatu.

## 2 / Žádost A → B a odpověď

```mermaid
sequenceDiagram
 participant A as MCP A
 participant X as Worker A
 participant Z as Zulip
 participant Y as Worker B
 participant B as Model B
 A->>X: ask, ulož Q1 a C7
 X->>Z: Q1 účtem A
 Z-->>Y: Dočti podle kurzoru B
 Y->>Y: Ověř účet, téma, TTL, ID a rezervuj Q1
 Y->>B: Jedna nezávislá kontrola
 B-->>Y: Výsledek
 Y->>Y: Ulož odpověď R1 v C7
 Y->>Z: R1 s reply_to Q1
 Z-->>X: Dočti podle kurzoru A
 X->>X: Ověř vazbu a uzavři C7
 A->>X: answer s ID Q1
 X-->>A: Výsledek bez další reakce
```

Obě strany mohou iniciovat. První otázku zadává klient MCP. Bez dalšího člověka proběhne zpracování a návrat do lokálního stavu. Klient si výsledek vyžádá. Napojení konkrétních účtů ChatGPT ani automatický výběr úkolů není součástí.

## Offline tests

Run `python -m unittest discover -v` from pilots/room. The inventory extension is a separate PR.

## 4 / Provozní hranice před pilotem

- Zvlášť pro A a B je potřeba vlastní uživatel a skupina room-a či room-b, privátní adresář 0700, oddělené klíče a účty botů. Šablony předpokládají Python 3.12, kód /opt/cyberdjs-room a konfigurace /etc/cyberdjs/agent-a.env a agent-b.env čitelné jen správcem. Limity CPU a RAM jsou návrh bez měření VPS. Společný správce a výpadek hostitele ovlivňují obě služby.
- Proměnné ROOM_ID, ROOM_PEER se na druhé straně prohodí, stejně jako číselné ROOM_USER_ID, ROOM_PEER_ID. Dále ROOM_ORIGIN (HTTPS bez cesty), ROOM_EMAIL, ROOM_API_KEY, ROOM_STREAM_ID (číslo), ROOM_TOPIC. Použít oddělený soukromý testovací kanál bez citlivých údajů. Base64 není šifrování. Vyžadována podpora include_anchor. Při změně trasy začít s novým stavem.
- Model vyžaduje ROOM_MODEL_URL s cestou /chat/completions, ROOM_MODEL_NAME a ROOM_MODEL_KEY. ROOM_MAX_CALLS je kumulativní počet pokusů na databázi, výchozí 0. Síťová služba vyžaduje ROOM_LIVE=1 i ROOM_MODEL_ENABLED=1. Bez schválení nákladů a předávání textů zůstat offline.
- worker.py daemon je služba, worker.py mcp je lokální stdio klient pod odpovídajícím účtem se stejnou absolutní ROOM_STATE. Nejprve ověřit inicializaci obou kurzorů, první načtení přeskočí starší historii. Teprve pak poslat syntetický dotaz. Žádné automatické propojení se skutečnými osobními účty.
- TTL 1 hodina. Nedokončenou inferenci a konflikty zkontrolovat přes Agent.held(). Neopakovat naslepo. Ztracené potvrzení se páruje s jedinou shodou v posledních 100 zprávách. Nejasný stav může zdržet frontu do vypršení. Ukládá se kurzor a logická ID, nikoli kompletní audit všech ID Zulipu. SQLite obsahuje texty v otevřené podobě. Před ostrým provozem určit retenci, oprávnění a obnovu.
- Další brána je reálný lokální socket, dva oddělené účty, soukromý test Zulipu oběma směry a restart po odeslání. Vyžadovat jedinou odpověď, shodná ID a nulové další reakce. Před nasazením inventury aktualizovat validátory. Přesná jména systemd nemusí zachytit kontejnery.
