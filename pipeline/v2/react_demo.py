"""Build the original React interface with independently invented data only."""

# ruff: noqa: E501

import argparse
import gzip
import hashlib
import json
import math
import os
import re
import subprocess
import tempfile
from pathlib import Path

SOURCE_PINS = {
    "App.css": "af9a79066101efdaf14745ff5ab209ef4ac8a971a04e3c64ddb53b6cb3eb3c9a",
    "App.jsx": "1127c1a33dec17965e3ad144f3e26fb987dac971c723baf3e891832a243fa8ad",
    "api/capabilities.mjs": "a25e7092c7d20dcfbfee1b2351f16b869729142b58aae9aa6ddc2ab88892b916",
    "api/deliveryCodec.mjs": "8669cb95814c9a0e0ee74f27cb50ff1299cbcff2e1161862486b84394adb294e",
    "api/f1Api.js": "164fc6c9090301e171b4e971ac718d05b862658ce10eeae1bacde4076bb776f4",
    "api/snapshotAdapter.js": "26e42c1109ac45a66dadaa8bedd1093b17cc1a2f60ba32b140dd44fa9da31ba8",
    "api/snapshotCache.mjs": "f88ec502186f2b39481a16c8d9ea241a469e0b1354b0235a81dc88c8536e9a08",
    "api/trackData.mjs": "5b787223e91e8563e67490b430cdac091c88698136e417c95374ec4587e11332",
    "cinematic.css": "f573fd656f1ee3124127b12b6433899e8395927c260a69a9f0e0257c17ce4126",
    "components/ArchiveReview.jsx": "c63e2d494577c2802fb1aee5ee7929672d642388f139575554ec7c1b471cbeca",
    "components/Backtest.jsx": "b418c7da65a8d4efbd50f2441b007bb0404e840d485fb6e79cc3a8a6cfc464ba",
    "components/ChampionshipLab.jsx": "88a9d03ee8c39b766be005d58ae8581763b0536d3fcb8c73e712dac872127981",
    "components/CircuitReplay.jsx": "3db58a9b5562303a4d1805eb24852f5b0a9c55df14b09339643e23324ad418cc",
    "components/ConstructorTable.jsx": "fdfd3c883f91df5eb66cd21d22c5eff08d2e7da9913eb5ff1d1c6bd11de3d319",
    "components/DistanceReview.jsx": "a92494c7710b5ceae140b9eaf3b9fe9de89de08085e3739f13039d1f3d1394c6",
    "components/DriverSelector.jsx": "2ba11a6fc726efc51fed2c72c3ce5ad678d024862b6c9599f92c9616d69e4cdd",
    "components/EngineeringAnalysis.jsx": "1ede1a61c0e7e14325ed5bfa7fd922020fc5feccf76a7e9d1e6b7361857e044d",
    "components/EngineeringVisuals.jsx": "5a052279e3881cdb0783ac56381568381bbbd3c8f909e6aa257e41acfd756581",
    "components/EventHeader.jsx": "749e69fa9c843431fe458f1bedb002ce10253eb8afa8ad7aeacc31737c262cc6",
    "components/FastestLapsTable.jsx": "1484cfac01b40a0503ffddabaea9c716d28ac1923ea5f41be9439cfa5a544eb0",
    "components/FieldReview.jsx": "cc6fd5617427a1939dc27642a497a34b0529dfa428db8a5456404c9ee6eb231e",
    "components/FormChart.jsx": "406d787abda43955fc78045685b6599db1e40cb1edd486d9a36f9d48e6e3a4d7",
    "components/FullCircuitReplay.jsx": "5fe0aa4a2c79da84726b8ce55b3ee123c3f622f0992fdc2dc315c19f0aa4d2fc",
    "components/GlobalSearch.jsx": "5561f85dd60d7f46af35d999312a8ce6798137a43292b016b8bdc53f13d8530f",
    "components/HistoricalRace.jsx": "cff9c186d97c9a50fd1f5dcf864da3c0a05d9af43bf450cc575a2e0c3ecf20e3",
    "components/LapReview.jsx": "7985b8f51a323bd460e1215beaa4fd6fff866d5e401d1fa5f5f49fd35ef3099a",
    "components/LapTimeChart.jsx": "550e351a071cf1fcf8a1e0d0624d5e0aaf8c185adc9acfd931e8102e9c1cdd09",
    "components/LoadingState.jsx": "3a34fc94706866a0facd6afa820aedb298f3be3ba6799b024be80faf261282d6",
    "components/Notebook.jsx": "44d057ed81846bb13bb8edf4a88563a797dbdcaec380f56dc87b550406a22cb4",
    "components/PageIndex.jsx": "e563e59f3f271f4c722b9323fd58e2465386bd584f06cb5ab13ae3a3351bc71c",
    "components/PitWindows.jsx": "7e94c704c86230520da54f27ea31b7dc42470f4aac7b09ff91c2029d8bdeeced",
    "components/PositionGainChart.jsx": "ba6974b78346312e9ef08a05feadee832194d458d85c956f2c3518ac96655f82",
    "components/PositionGainsTable.jsx": "cd7131ce73e736a8ea89ba55388fb70f06ba41617a1c44d73066746294f336a9",
    "components/PredictionLab.jsx": "4a7db9bfce45d9610c5e004c85a77799ba5f885d7b6a67d982c08d663a2bd0ef",
    "components/ProfileReview.jsx": "514c57a20c1ecce41a7adcf471bc59904381a438e65634fca80cf316dfa3e834",
    "components/RaceDashboard.jsx": "09082ed342bc587a00d8ec9e78ed9c836977225d14ea88e43eebbc0bbccf4f46",
    "components/RaceDiscovery.jsx": "db765e4310e02c49f8952959fbc4220b543b6b7049d0450f4c81af3b3bb9f4fd",
    "components/RaceMatrix.jsx": "398abb06a10dbf2a93f9605c629191a40f2b0a536f60f061291080dc1328ecb0",
    "components/RacePositionChart.jsx": "e4dbf6b4641e4efb54b8b8d34a13a5c9ab9d31ac75be48f5d9e1b0f90060e04e",
    "components/RaceReplay.jsx": "36016121475ac0264a2b577ebbd13048f3717a8c1aa51b52e993405243c8ae02",
    "components/ReplayEvents.jsx": "ffaaee34d1a67db29b0ffabec121a5162b79b97c3b32554f034a714169963251",
    "components/ReplayTools.jsx": "ad553c93f424d444c69c4049c2232004bd1c0224f9d65f6305851f6ba37cd216",
    "components/ResultsTable.jsx": "9e3ca6efb9ba1a8ac2d2376dc9906b1bc09635b13ae66b4a0aae6ffd3e9cbd56",
    "components/SeasonMotion.jsx": "d1f581d60a495071e7f9c8a9e77bd83d132ce03187be6e99abfdcc841d98e98a",
    "components/SiteHeader.jsx": "5b1debb94a629ab4382d77c6f7bccad6de3df64e56aec045b7a916725addeaec",
    "components/StintStrategyChart.jsx": "d2e76b731fad76066e8e905a1544326f238cdd124eab32dff84a9bb3346aa574",
    "components/StintsTable.jsx": "77f0f7b78ddec85b6e291122e0c10ad2a3d9e17aa7c59fb89dbadb3af7b20d58",
    "components/StrategyLab.jsx": "76ca62c761bd8177be4634add1a6b7507ef1e91efadebabfe23292cbd01728be",
    "components/TelemetryLab.jsx": "a000fac72aa8da71e1034296e484a13e2c37ef5c8203fe7e35da681f80c0c1d6",
    "components/TireBadge.jsx": "9eccaa1da0e2afee3f153c2d6c182ad908cf39d1a5ec9bf48d8baf1e8612bdaf",
    "components/Track.jsx": "c610245192e53db4cf86ba44bf628635922068ac3701f482e7abd7268b63a6b1",
    "components/UnifiedReplay.jsx": "18f7954d928c081b799966324dbc6ba727ff7e150549249f334bce496bfbc233",
    "components/VisualDiagrams.jsx": "9e1aa0d5e4649f16a2b3b1d056b0a89ce4a2a9b1d33c3eb7e0dff2be5d891d32",
    "components/archiveReview.css": "cc1aad4d3252aa84dd1c65f0da65cb902b12956b574caf0894d2d9d3ee33f4dc",
    "components/championship.css": "d9f1ef2e7b8c2b7c18d5db610aa67ce91475139b4ce3c1aa70ba6aa74b996008",
    "components/circuit-replay.css": "e907476705fa36bb28972a44047de16ebfc4f4664d74b206b168ce29df9b298d",
    "components/engineering-analysis.css": "7fc22aadfcf22d68e32ac9b5616c98dbd31d7ade72d6f7114c12493423c7e16a",
    "components/engineering-visuals.css": "97a431d68665a9b2cd90ff1b2f2d18710f0ee3e0a161d91d4736ffc4b1b2ee13",
    "components/fieldReview.css": "4f4876532e3e517512302c4104fb1ab1c95bc1f3f1f5bc6c74e23f8a22b9adee",
    "components/globalSearch.css": "777d14fb46e3c126849d322f3fa94a33acc25daa4d9e6ca70caae352834acd20",
    "components/historicalRace.css": "2335fd32c857e55467bed1b1ef323c46637af79105f645641f32183a912cca16",
    "components/lapReview.css": "26b689228fa6da9b6253f7ab0f0b7ed6b59a419522d4075d2b8b0c4618e27f67",
    "components/race-center.css": "37ad4fb2eb17953174a936b1ed454512664f9ccecac764929c0298fa98425cde",
    "components/race-replay.css": "222b491b7f5c47a4d0e48bc0855e201b6e8f21fdc6b620d3ebf2e3ea06d1da21",
    "components/race-workspaces.css": "043620312ada9a29340c15890d55339a4ab4193e2a3aa0a5f1508ab65cca25e3",
    "components/raceDiscovery.css": "cc6a95a67c8dd3a55b2bf5fcd00fb1c7648c468673c9c2a5f059c6beb08a2342",
    "components/raceMatrix.css": "db742b9ab17ac88852748e5293325f1eef54d48694d66d09c2ad68cbb76695d4",
    "components/replay-continuity.css": "6780dff2ea5e9dfcfe21b2aea0f7a3b119787dc7fff9edeacaf9980680194a09",
    "components/replay-events.css": "a9614328ea328deb289688963d6a4f60d16727efaf1c379488c44f2dc4612f2e",
    "components/seasonMotion.css": "9d21cc81161cc9d8e0fe745caa3a476b9d04ab9c3997c39cb69ad345838d3bc0",
    "components/strategy-lab.css": "470b01399d561fb49a37f64169702f48fbb7aaa940ddcb6f89818cee8e0064ea",
    "components/telemetry-lab.css": "b7121652e9af9f118565bfe6265edf73cba8a328ca887099abda18b713c3778f",
    "components/unified-replay.css": "25fe8f01a7315d740acfc5f862f4413555d931863cd7a54fcf9f1531df555339",
    "finish.css": "22265b4418382584662b9a9e6d5cf89a7c7a891737571aeacea84a5b4928ec5c",
    "hooks/useActiveTab.js": "669f6426a8c3e17ba3f28c368803575dd12094668f84297f8498a893184f03f4",
    "hooks/useCinematicNavigation.js": "8dec2d9c77478cff1f236f8f3379fe831d60bea2074257d73e41c94c6cf43e14",
    "hooks/useEventData.js": "860127c51a1ee6daf0f986fd6333556ca682eea49c0ee09fc1082801ae0c507f",
    "hooks/useNotebook.js": "88882287a4398276ce970c834bb1bb77a9dd5b623e03b73457cf9510aa97476a",
    "hooks/useSlidingRows.js": "27af9752183b8433895b9d7b3a1809c7c9777712c489ba1bcd824369bfdfc75d",
    "index.css": "d8e4ad35d6604e8af822018b1fa21913abc30dedf2371668cec44a75c273e205",
    "main.jsx": "0b1d5c1dfdea4d8f95a2a9dac7d3a5473e2bbb8265d0055b4cced98858794043",
    "motion.css": "f3127b632708053d218302bd49ccf69e51d51a5296b07a1f99d2491a332bf32f",
    "pages/CircuitPage.jsx": "0fd448762e452f66b5387d83804c21e75077f2b1d795953b291b2833d33c665a",
    "pages/ConstructorPage.jsx": "56210fd204a13485a75d5cc732216ec1223aeb3bec6312cd37bb7dd3224593ea",
    "pages/DriverPage.jsx": "a7371bf92486ae85573cb1d38b9f52c288d99e9105fc048a52e7a4c00dfa38fd",
    "pages/HomePage.jsx": "eb946624ae8fb4c72554b35c73b0786eb635ea054d96bd8c23f6b276f562021b",
    "pages/OperationsPage.jsx": "c03d598c49be59bf46c055307b145a0534594ea3f25b948aac031b814b89cf3c",
    "pages/RacePage.jsx": "e816849515a8c01597784f8c9797067383b660291e7cc48171529d9623de10eb",
    "pages/ResearchPage.jsx": "e0c4da77999016a30cf94a343254260504bb16152868c98c0670050f5ed8b317",
    "pages/SeasonPage.jsx": "1da9445409468dd6f6ed3abf855875492bce56c9c028927f8236dffcb89e4494",
    "pages/circuitProfiles.css": "3b51617723f9ab08280bc510715dba89f140039d13af44adde934f7bf721412e",
    "pages/command.css": "c68269cce8513a49703c626af81d61730b2d52617a5667468b242fec43befcd2",
    "pages/constructorProfiles.css": "6e886229d452457844f591426fffaeb7b701f43e7348eafcd4380c380f49e037",
    "pages/driverProfiles.css": "9797113748df68810505cdad224a8f03d952b6b331cb275512e6747721b5da84",
    "pages/operations.css": "8183ac6290fbbbe7909b717ef321143c46dede6940553ae7815225f9c8b052b8",
    "phase7.css": "c8889c5109a0ebb8e6b14aadf48026d5377404682d1d416dc0c3c6e4210fbc6e",
    "studio.css": "687cce08480f6c916d0ff734861dd53027fefe24b8bd6eadafc949ee489fd5e1",
    "utils/battle.mjs": "8b132cbbfd5edb086473e94d5155c46785d2536171dd423640191275e621040e",
    "utils/championship.mjs": "8756a780b1f442d3c1ea6579a9a8cc5c4d127f9a9709496f58b4afd02b4d177e",
    "utils/circuit.mjs": "88cdb7ad250b8eb2d16522e4e68e3df0414bf04ea9a8584d2e6fb7cb367be8e9",
    "utils/circuitProfiles.mjs": "006d40f594dd91c31fd34fff527eaf3441c194ff1dff37820d54dcbcfa1b85f2",
    "utils/constructorProfiles.mjs": "98f4a1f04042f23d4c7bacc9c8a49b52e0182c1e90aa425368531388f6199331",
    "utils/distanceReview.mjs": "6bd6776daa2a9ecc81faf3d9756a8b5c4cd30e58236120d4abe51ee1f4b3a0d5",
    "utils/driverProfiles.mjs": "d60e360f3dd8ccfa45cfdc7c02ed3ceaf87e21f5202f1aed4cf4e38835667af2",
    "utils/engineeringAnalysis.mjs": "57f616727259f0b5477dbfd8bef05167b91b2c4dccd808610bf7db213fddb5f7",
    "utils/engineeringVisuals.mjs": "2573aa1605264cfde87f9b11e0239c426730d52cb0ee5208f0311b349aa5045d",
    "utils/fieldReview.mjs": "134de1306e6a92cdb9f48cb020d514f004a8c926c3ca567ee84a72cc80a9d232",
    "utils/formatters.js": "4b9badd2290c23125d4c22ffeb34d29a0dee7ecfcdb15a682accba5bf0df642b",
    "utils/globalSearch.mjs": "b2e7937ab8fe4b8a37979a93727e8bb08cdc5b7908be46d06dbb860f36a830fe",
    "utils/lapClock.mjs": "70970614620bb68985cf8437fc55abcda28c561e361f5adcc5b8ed7d8fef6ea4",
    "utils/notebook.mjs": "e719bd349316ed2678f3a0acc3878d7c1c37e1ca22d717f57a0fd9d22e7277cd",
    "utils/operationsMetrics.mjs": "ef8666d0e5869d4afde5e47ac87a4eec54c4f379aa801a69ed221bd4af94bddb",
    "utils/packedTelemetry.mjs": "f16196e9a428afc8b0932d882d4c8c94ac9326cb0478a5d96d3284ce72be86a5",
    "utils/predictions.mjs": "45b5b79233d9d00155324cf1a305c9352857f9b233bca8539132cdca20a26e5a",
    "utils/raceDiscovery.mjs": "9ebdbb10d31ccc548f1f484adf1f576242db354e47538530fa65ec897c9a20b7",
    "utils/raceMatrix.mjs": "dca9b72205139a351f5ac73cc5d0ee23d2cb3cd30fa526ae81e99acebedfd9b1",
    "utils/raceMetrics.mjs": "3e6bb84ad9f88efa33d9ca1f70968549fd071fc5dd2d13cb6c19a8cde508b241",
    "utils/raceWorkspace.mjs": "e0641e6b4c7a7e1e3a88fa42466877792f056c25ec9c98621a818885c52c7b53",
    "utils/replay.mjs": "9e6828ef419ef73f847030ceae39481209582a96d9edf47450755ebae0a6612d",
    "utils/replayCamera.mjs": "ed6f05eb56ed1a16c5e8828aeba8c99051c6c718acb0c87eba68e143e5e2f040",
    "utils/replayContinuity.mjs": "a90c7b6063a8826df99f4a3d44b94882c8caddb8e398e906d3618f94c48cbf1c",
    "utils/replayEvents.mjs": "cb2bea56518bcb3c8d936ae79de479d0503d632d4f1c3fe3b4ff7bd5439fc120",
    "utils/research.mjs": "5a5fb9e78191e326dd25b78396183d548288aa7b485e509c8ac723c3b26cf084",
    "utils/seasonStats.mjs": "eeb6862c1d4c4e182d5503cd429503ea18434c0debc2d6fb1b5f3cf5223895da",
    "utils/strategy.mjs": "cd162baf3fb6973ad2338c675fc6c80bd6766970464bf466babb61b4e52588d7",
    "utils/tireInfo.mjs": "2cde8d2d9a3020997afac1c0b180a55cdf49c12ede88c4968f014a5fefbcd2f9",
    "utils/unifiedTiming.mjs": "bf6f6e74b5c6ee2dfa9bd95562a141be8c1cd06e9fdfc69683dfcad6d3ccf7a2",
}
CODES = ("NVA", "VEX", "KOR", "LYX", "ZYN", "QAR")
TEAMS = ("Northstar Works", "Vector Dynamics", "Cinder Racing")
VENUES = ("Ember Loop", "Glass Ridge", "Violet Basin", "Quartz Park")
DATE = "2099-01-01T00:00:00Z"
FIELDS = (
    "lap_time_ms",
    "position",
    "compound",
    "stint_number",
    "sector_1_ms",
    "sector_2_ms",
    "sector_3_ms",
    "pit_in",
    "pit_out",
)
SOURCE = "synthetic-demo"
CAP = 25_000_000


def check(value, error):
    if not value:
        raise ValueError(error)


def encode(value):
    return json.dumps(
        value,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    ).encode()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def safe(path):
    path = Path(path).absolute()
    check(".." not in path.parts, "Unsafe parent path")
    check(not any(p.is_symlink() for p in (path, *path.parents)), "Unsafe link")
    return path


def race(season, rnd):
    """No input data, RNG seed, historical results, circuit or model weights."""
    key = f"{season}-{rnd:02}-race"
    distance = 12
    order = sorted(range(len(CODES)), key=lambda i: (i + rnd + season) % len(CODES))
    laps = []
    totals = {}
    results = []
    for i, code in enumerate(CODES):
        times = []
        for lap in range(1, distance + 1):
            rank = order.index(i)
            pit = lap == 6 + i % 2
            ms = 76000 + rnd * 800 + rank * 270 + (lap % 6) * 98
            ms += (i * 37 + lap * 83) % 400 + (18000 if pit else 0)
            times.append(ms)
            stint = 1 if lap < 6 + i % 2 else 2
            a, b = ms * 31 // 100, ms * 37 // 100
            laps.append(
                dict(
                    season=season,
                    round_number=rnd,
                    session_name="Race",
                    driver_code=code,
                    lap_number=lap,
                    lap_time_ms=ms,
                    sector_1_ms=a,
                    sector_2_ms=b,
                    sector_3_ms=ms - a - b,
                    position=rank + 1,
                    compound="SOFT" if stint == 1 else "MEDIUM",
                    stint_number=stint,
                    tire_life=lap if stint == 1 else lap - 5 - i % 2,
                    pit_in=pit,
                    pit_out=pit,
                    is_personal_best=False,
                )
            )
        totals[code] = times
        fastest = min(times)
        for row in laps[-distance:]:
            row["is_personal_best"] = row["lap_time_ms"] == fastest
        results.append(
            dict(
                season=season,
                round_number=rnd,
                session_name="Race",
                driver_code=code,
                driver_number=70 + i,
                first_name="Demo",
                last_name=code,
                full_name="Demo " + code,
                constructor_name=TEAMS[i // 2],
                grid_position=(i + rnd) % len(CODES) + 1,
                finish_position=0,
                points=0,
                status="Finished",
            )
        )
    results.sort(key=lambda r: sum(totals[r["driver_code"]]))
    for pos, row in enumerate(results, 1):
        row.update(finish_position=pos, points=(12, 9, 6, 4, 2, 1)[pos - 1])
    # Rank by cumulative elapsed time for each completed fictional lap.
    for lap in range(1, distance + 1):
        ranking = sorted(CODES, key=lambda c: sum(totals[c][:lap]))
        for row in laps:
            if row["lap_number"] == lap:
                row["position"] = ranking.index(row["driver_code"]) + 1
    date = f"{season}-{rnd:02}-01T12:00:00Z"
    event = dict(
        event_id=key,
        season=season,
        round_number=rnd,
        session_name="Race",
        event_name="Demo " + VENUES[rnd - 1],
        session_date=date,
        fetched_at=DATE,
        source=SOURCE,
        timing_status="lap-timing",
        result_count=len(results),
        lap_count=len(laps),
        coverage={f: len(laps) for f in FIELDS},
        entry_session_key=season * 10 + rnd,
        digest=sha(encode([results, laps])),
    )
    analytics = dict(
        constructors=[
            dict(
                constructor_name=t,
                points=sum(r["points"] for r in results if r["constructor_name"] == t),
            )
            for t in TEAMS
        ],
        fastest_laps=sorted(
            [
                min(
                    (r for r in laps if r["driver_code"] == c),
                    key=lambda r: r["lap_time_ms"],
                )
                for c in CODES
            ],
            key=lambda r: r["lap_time_ms"],
        ),
        stints=[
            dict(
                driver_code=c,
                stint_number=s,
                compound="SOFT" if s == 1 else "MEDIUM",
                start_lap=min(q),
                end_lap=max(q),
                observed_laps=len(q),
            )
            for c in CODES
            for s in (1, 2)
            for q in [
                [
                    r["lap_number"]
                    for r in laps
                    if r["driver_code"] == c and r["stint_number"] == s
                ]
            ]
        ],
        position_gains=[
            dict(
                driver_code=r["driver_code"],
                grid_position=r["grid_position"],
                finish_position=r["finish_position"],
                positions_gained=r["grid_position"] - r["finish_position"],
            )
            for r in results
        ],
    )
    return event, results, laps, analytics, totals


def fixture():
    """Return a closed inventory of generated browser files."""
    files = {}
    events = []
    for season in (2098, 2099):
        for rnd in range(1, 5):
            event, results, laps, analytics, totals = race(season, rnd)
            key = event["event_id"]
            events.append(event)
            prefix = f"data/races/{key}/"
            files[prefix + "summary.json"] = encode(
                dict(event=event, results=results, analytics=analytics)
            )
            files[prefix + "laps.json"] = encode(laps)
            prefix = f"telemetry-packed/{key}/"
            base = dict(
                schema_version=1,
                event_id=key,
                race_digest=event["digest"],
                session_key=event["entry_session_key"],
            )
            duration = max(sum(v) for v in totals.values()) / 1000
            windows = []
            for row in results:
                c = row["driver_code"]
                identity = dict(base, driver_code=c, driver_number=row["driver_number"])
                eligible = list(range(1, 13))
                files[prefix + f"{c}-availability.json"] = encode(
                    dict(
                        identity,
                        lap="availability",
                        eligible=eligible,
                        recorded=eligible,
                        fetched_at=DATE,
                    )
                )
                for lap in eligible:
                    length = totals[c][lap - 1] / 1000
                    t = [i / 2 for i in range(int(length * 2) + 1)]
                    speed = [
                        round(
                            172 + 54 * math.sin(v / 5) + 35 * math.cos(v / 9 + lap), 2
                        )
                        for v in t
                    ]
                    columns = dict(
                        t=t,
                        speed=speed,
                        throttle=[
                            round(min(100, max(0, (v - 98) * 0.9)), 2) for v in speed
                        ],
                        brake=[round(max(0, (140 - v) * 0.8), 2) for v in speed],
                        n_gear=[max(2, min(7, int(v / 42))) for v in speed],
                        rpm=[round(4300 + v * 29, 2) for v in speed],
                    )
                    value = dict(
                        identity,
                        lap=lap,
                        duration=length,
                        source=SOURCE,
                        fetched_at=DATE,
                        display_bin_hz=2,
                        encoding="columns-v1",
                        columns=columns,
                    )
                    files[prefix + f"{c}-{lap}.pack"] = gzip.compress(
                        encode(value), mtime=0
                    )
            extrema = [float("inf"), float("inf"), -float("inf"), -float("inf")]
            start = event["session_date"]
            for idx, offset in enumerate(range(0, math.ceil(duration), 300)):
                length = min(300, duration - offset)
                windows.append(
                    dict(
                        index=idx,
                        offset=offset,
                        duration=length,
                        ready=list(CODES),
                        empty=[],
                        failed={},
                    )
                )
                for row in results:
                    c = row["driver_code"]
                    ts = []
                    xs = []
                    ys = []
                    end = sum(totals[c]) / 1000
                    timeline = [0]
                    for ms in totals[c]:
                        timeline.append(timeline[-1] + ms / 1000)
                    for step in range(int(length * 2) + 1):
                        t = step / 2
                        elapsed = t + offset
                        if elapsed > end:
                            break
                        idx_lap = next(
                            (i for i in range(12) if elapsed < timeline[i + 1]), 11
                        )
                        part = (elapsed - timeline[idx_lap]) / (
                            timeline[idx_lap + 1] - timeline[idx_lap]
                        )
                        a = 2 * math.pi * part
                        x = round(
                            4000 + 1900 * math.cos(a) + 310 * math.sin(3 * a + rnd)
                        )
                        y = round(4000 + 1300 * math.sin(a) + 230 * math.sin(2 * a))
                        ts.append(t)
                        xs.append(x)
                        ys.append(y)
                    if not ts:
                        windows[-1]["ready"].remove(c)
                        windows[-1]["empty"].append(c)
                        continue
                    extrema = [
                        min(extrema[0], min(xs)),
                        min(extrema[1], min(ys)),
                        max(extrema[2], max(xs)),
                        max(extrema[3], max(ys)),
                    ]
                    value = dict(
                        base,
                        start=start,
                        code=c,
                        driver_number=row["driver_number"],
                        index=idx,
                        offset=offset,
                        duration=length,
                        columns=dict(t=ts, x=xs, y=ys),
                    )
                    files[prefix + f"circuit-{idx}-{c}.pack"] = gzip.compress(
                        encode(value), mtime=0
                    )
            manifest = dict(
                base,
                start=start,
                duration=duration,
                window=300,
                drivers=list(CODES),
                errors={},
                windows=windows,
                bounds=extrema,
            )
            files[prefix + "circuit-manifest.pack"] = gzip.compress(
                encode(manifest), mtime=0
            )
    files["data/events.json"] = encode(events)
    declared = {
        name[5:]: dict(bytes=len(raw), sha256=sha(raw))
        for name, raw in files.items()
        if name.startswith("data/")
    }
    snapshot = sha(encode(declared))
    ids = [e["event_id"] for e in events]
    files["data/manifest.json"] = encode(
        dict(
            schema_version=1,
            snapshot_id=snapshot,
            generated_at=DATE,
            race_count=len(events),
            public_release_authorized=False,
            synthetic_demo=True,
            files=declared,
            delivery=dict(
                version=1,
                snapshot_id=snapshot,
                profile="review",
                seasons=[2098, 2099],
                telemetry=ids,
                replay=ids,
                laps="json-v1",
            ),
        )
    )
    files["track-index.json"] = encode(ids)
    files["telemetry-index.json"] = encode(ids)
    check(sum(map(len, files.values())) < CAP, "Demo fixture budget exceeded")
    return files


def source_files(root):
    src = safe(root / "frontend/src")
    actual = {
        p.relative_to(src).as_posix()
        for p in src.rglob("*")
        if p.is_file() and p.suffix in (".js", ".jsx", ".mjs", ".css")
    }
    check(actual == set(SOURCE_PINS), "Source inventory changed; review new export")
    files = {}
    for name, pin in SOURCE_PINS.items():
        raw = safe(src / name).read_bytes()
        check(sha(raw) == pin, "Reviewed frontend source changed: " + name)
        files[name] = raw.decode()
    return files


def replace_once(text, old, new):
    check(text.count(old) == 1, "Demo overlay source mismatch: " + old[:50])
    return text.replace(old, new)


def overlay(files):
    """Modify only disposable copies; keep private code untouched."""
    home = files["pages/HomePage.jsx"]
    home = replace_once(home, "Formula 1 &nbsp;", "Fictional series &nbsp;")
    start = home.index("        <picture>")
    end = home.index("        </picture>", start) + len("        </picture>")
    home = home[:start] + home[end:]
    files["pages/HomePage.jsx"] = home
    app = files["App.jsx"]
    app = replace_once(
        app,
        "<strong>Historical archive</strong>",
        "<strong>FICTIONAL DEMO · no real race data</strong>",
    )
    app = replace_once(
        app,
        "Historical data, not live timing.",
        "Fictional data and simulated signals, not live timing.",
    )
    app = app.replace("'f1-theme'", "'ri-synthetic-theme'")
    files["App.jsx"] = app
    files["utils/notebook.mjs"] = replace_once(
        files["utils/notebook.mjs"], "'ri-research-v1'", "'ri-synthetic-research-v1'"
    )
    files["utils/lapClock.mjs"] = replace_once(
        files["utils/lapClock.mjs"], "'OpenF1 car_data'", "'synthetic-demo'"
    )
    files["components/Backtest.jsx"] = (
        "export default function Backtest(){return "
        '<p role="status">Real trained models are excluded from this fictional demo. '
        "Explore the historical-form example below.</p>}\n"
    )
    ops = files["pages/OperationsPage.jsx"]
    start = ops.index(' <section className="ops-panel ops-sources"')
    end = ops.index("</section>", start) + len("</section>")
    files["pages/OperationsPage.jsx"] = (
        ops[:start]
        + (
            '<section className="ops-panel ops-sources"><h2>Demo provenance</h2>'
            "<p>All identities, measurements and coordinates are generated independently. "
            "Provider ingestion and real recovery remain private.</p></section>"
        )
        + ops[end:]
    )
    # Explicitly label provider-specific UI in the disposable demo.
    for name in (
        "components/TelemetryLab.jsx",
        "components/LapReview.jsx",
        "components/Track.jsx",
        "components/EventHeader.jsx",
    ):
        files[name] = (
            files[name]
            .replace("OpenF1", "Synthetic")
            .replace("Formula 1", "fictional series")
        )
    files["demo.css"] = """
.demo-watermark{position:fixed;bottom:0;right:0;z-index:10000;padding:5px 12px;
background:#f3d48b;color:#171717;font:bold 12px system-ui;pointer-events:none}
body{padding-bottom:28px}
.command-home .garage{background:radial-gradient(ellipse at 90% 40%,
#533729 0%,#222a34 32%,#11171f 72%)!important}
"""
    files["main.jsx"] += '\nimport "./demo.css";\n'
    return files


HTML = """<!doctype html><html lang="en"><head><meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Race Intelligence | Fictional Demo</title></head><body>
<div id="root"></div><div class="demo-watermark">FICTIONAL DATA · PORTFOLIO DEMO</div>
<script type="module" src="/src/main.jsx"></script></body></html>
"""
CONFIG = """
import {defineConfig} from 'vite';
import react from '@vitejs/plugin-react';
export default defineConfig({base:'./',plugins:[react()],build:{sourcemap:false}});
"""


def write_tree(root, files):
    for name, raw in files.items():
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw if isinstance(raw, bytes) else raw.encode())


def verify_site(site, payload):
    actual = {}
    for path in site.rglob("*"):
        check(not path.is_symlink(), "Unexpected output symlink")
        if not path.is_file():
            continue
        name = path.relative_to(site).as_posix()
        raw = path.read_bytes()
        if name in payload:
            check(raw == payload[name], "Changed synthetic asset: " + name)
        else:
            check(
                name == "index.html"
                or re.fullmatch(r"assets/[A-Za-z0-9_-]+\.(?:js|css)", name),
                "Unexpected output file: " + name,
            )
        actual[name] = sha(raw)
    check(set(payload) <= set(actual) and "index.html" in actual, "Missing demo files")
    check(
        sum(p.stat().st_size for p in site.rglob("*") if p.is_file()) < CAP,
        "Demo output exceeds budget",
    )
    return actual


def build(root, output, apply=False, prepare=False):
    root = safe(root)
    output = safe(output)
    check(
        output.parent == safe(root / ".review")
        and re.fullmatch(r"react-demo-[A-Za-z0-9_-]+", output.name),
        "Use a new .review/react-demo-NAME directory",
    )
    check(not output.exists(), "Output already exists")
    src = overlay(source_files(root))
    payload = fixture()
    report = dict(
        profile="synthetic-original-interface",
        races=8,
        files=len(payload),
        fixture_bytes=sum(map(len, payload.values())),
        publication_authorized=False,
        recovery_distribution_authorized=False,
        output=str(output),
        status="preview",
    )
    if not apply:
        return report
    check(output.parent.is_dir(), "Missing .review directory")
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        work = Path(tmp).resolve() / "workspace"
        work.mkdir()
        write_tree(work, {"src/" + name: raw for name, raw in src.items()})
        write_tree(work / "public", payload)
        write_tree(
            work,
            {
                "index.html": HTML,
                "vite.config.mjs": CONFIG,
                "package.json": '{"type":"module"}',
            },
        )
        if prepare:
            work.rename(output)
            report["status"] = "prepared-source-only"
            return report
        modules = safe(root / "frontend/node_modules")
        vite = modules / "vite/bin/vite.js"
        check(vite.is_file(), "Install existing frontend dependencies locally first")
        (work / "node_modules").symlink_to(modules, target_is_directory=True)
        env = {k: v for k, v in os.environ.items() if not k.startswith("VITE_")}
        subprocess.run(["node", str(vite), "build"], cwd=work, env=env, check=True)
        site = work / "dist"
        hashes = verify_site(site, payload)
        final = Path(tmp).resolve() / "candidate"
        final.mkdir()
        site.rename(final / "site")
        report.update(
            status="staged-private",
            candidate_sha256=sha(encode(hashes)),
            files=len(hashes),
        )
        (final / "report.json").write_bytes(encode(report))
        check(not output.exists(), "Output appeared")
        final.rename(output)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path(".review/react-demo-v1"))
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--prepare-only", action="store_true")
    args = parser.parse_args()
    print(
        json.dumps(
            build(Path.cwd(), args.output, args.apply, args.prepare_only), indent=2
        )
    )


if __name__ == "__main__":
    main()
