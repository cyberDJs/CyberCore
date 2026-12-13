# CyberDJs Room R3 · jeden VPS, dvě identity

Pracovní kandidát. Bez nasazení na VPS. Inventura a piloti jsou záměrně oddělení. Agent nemá oprávnění volat inventuru. Oba patche jsou vůči stromu CyberCore, pilot je nový adresář bez importu do produkčního balíčku.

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
 X->>Z: hello s náhodnou výzvou
 Z->>Y: Výzva po inicializaci kurzoru
 Y->>Z: ack s vlastní výzvou
 Z->>X: Potvrzení
 X->>Z: final
 Z->>Y: Potvrzení připravenosti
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
- TTL 1 hodina. Nedokončenou inferenci a konflikty zkontrolovat přes Agent.held(). Neopakovat naslepo. Ztracené potvrzení se páruje s jedinou shodou v posledních 100 zprávách. Nejasná zásilka čeká na ověření, ostatní položky mohou pokračovat. Ukládá se kurzor a logická ID, nikoli kompletní audit všech ID Zulipu. SQLite obsahuje texty v otevřené podobě. Před ostrým provozem určit retenci, oprávnění a obnovu.
- Další brána je reálný lokální socket, dva oddělené účty, soukromý test Zulipu oběma směry a restart po odeslání. Vyžadovat jedinou odpověď, shodná ID a nulové další reakce. Před nasazením inventury aktualizovat validátory. Přesná jména systemd nemusí zachytit kontejnery.

## R3 / Isolated acceptance plan · not deployed

Use two separate Linux users and empty private state directories on an isolated Linux test machine. Keep all production credentials out. Before allowing live traffic:

1. Run the offline suite from this directory with python -B -m unittest discover -v. Require a real pass for test_stdio_socket_zulip_roundtrip, including the subprocess, not a skip.
2. Provision a disposable private channel with only the two approved bot IDs. The adapter checks the account, channel metadata and subscriber list before reading or sending. Missing evidence stops the operation. Membership checks cannot prevent concurrent changes, later invitations, or administrator access. Use synthetic text only. No credentials in logs.
3. For a separately authorized integration run, initialize both workers against a fresh topic with model endpoints restricted to an isolated local test double and a bounded call count. Queue the first ask before starting the peer. Confirm that only control traffic leaves until the authenticated handshake succeeds.
4. Via each user's MCP session issue one ask in each direction with unique synthetic labels. Read answer by returned ID. Require two requests, two correlated replies, one inference per side and no third turn. Re-deliver a duplicate, interrupt delivery after a successful POST and before acknowledgement, restart, and confirm no duplicate billing or message. Compare the channel history, both journals and call counts. On failure stop the test workers and preserve redacted evidence.
5. Explicitly test an unauthorized third member, a public channel, missing membership evidence and a changed topic. Require zero unauthorized sends. Use separate synthetic fixtures without exposing any real conversation.
6. Stop both workers and revoke disposable credentials after the test. Do not retry unknown outcomes. Agent.held() includes unresolved expired sends and interrupted inference. Cached inference results can resume on the next flush before expiry. Results missing from the cache stay on hold.

## R3 / Provozní chování

- CC187-04. Po inicializaci kurzoru si obě strany přes privátní téma potvrzují připravenost pomocí hello, ack a final. Každý proces používá novou náhodnou výzvu. Fronta čeká na ověření. Jde o kontrolu při startu, průběžnou dostupnost protistrany nezaručuje. Při ztrátě potvrzení se ověřuje historie posledních 100 zpráv. Pokud je důkaz nedostupný, je třeba ruční kontrola.
- CC187-05. Jedno vlákno vlastní síťové operace a model. Lokální MCP požadavky obsluhuje samostatné spojení SQLite. Po požadavku na zastavení se dokončí probíhající operace. Výsledek modelu se uloží pro další start. Při nejasném výsledku ask se požadavek nesmí automaticky zopakovat.
- CC187-06. MCP status(request_id) vrací jen request_id a status. Hodnoty queued, waiting, answered, uncertain, held, expired a unknown označují frontu, čekání na odpověď, přijatou odpověď, nejisté doručení, pozastavení, expiraci a neznámé lokální ID. Stav nevrací obsah zpráv. Odpověď získá klient přes answer.
- Test python -B -m unittest -v test_process_r3 provozuje dva procesy s vlastními databázemi, skutečnými rourami MCP stdio a simulovanými rozhraními Zulipu a modelu. Po restartu ověří uloženou odpověď i počet volání. Produkční unixový socket má vlastní test a musí projít na Linuxu, který jej povolí.

## R4 / Ukončení workeru a konfliktní potvrzení

- CC187-05. První SIGTERM spustí čtyřsekundovou lhůtu. Další SIGTERM ji neprodlužují. Po vyčerpání času čekání na síťové vlákno proces skončí kódem 75 bez finalizace Pythonu. Nedokončený požadavek s neznámým výsledkem zůstane pro ruční kontrolu. Nelze tím odvolat požadavek, který poskytovatel již přijal. Šablony systemd mají samostatný limit TimeoutStopSec=10s pro případ zablokování hlavního vlákna.
- CC187-07. Při shodě ID a rozdílném obsahu před expirací se záznam přepne do stavu held. Pokud je zpráva při prvním dohledání již na hranici TTL nebo po ní, bez přesné shody zůstane delivery_unknown (MCP status uncertain). Dříve uložený stav held se po expiraci nemění. V obou případech Agent.held() vrací ID pro ruční kontrolu a automatické přeposlání je zakázáno. Ostatní položky pokračují. Zprávu neopakovat ručně bez ověření historie.
- Regrese na izolovaném Linuxu s AF_UNIX se spouští z pilots/room příkazem python -B -m unittest -v test_r4. Test spouští worker.run s lokálním socketem a simulovanými externími službami. Po SIGTERM kontroluje oba SQLite soubory, jediný pokus o inferenci, odeslání nezávislé položky po restartu a řádné ukončení druhého procesu. Přeskočení testu není potvrzením funkčnosti.
