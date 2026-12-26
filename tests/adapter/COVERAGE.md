# Adapter regression suite: coverage (adapter x case)

Reply files live in `tests/adapter/replies/<adapter>/<case>.json` (documentation values only). The device-level behaviour
(sign-in, pauses, allow-lists, fake servers) stays in `tests/integrations/<adapter>/`. The suite here adds fixed replies for
the cases a firmware update tends to break: empty answers, wrong shapes, error replies, older firmware.

Columns: N normal reply (integration fixtures) | E empty / no data | S wrong shape | X error reply | O older firmware.
`+` = covered by the integration tests, `R` = covered by a reply file here (added by LA34), `-` = not applicable
(the adapter has no translation step of its own, or it is a write adapter).

Before (integration tests only) and after (with this suite):

| adapter | N | E | S | X | O | reply files |
|---|---|---|---|---|---|---|
| adguard | + | + R | + R | + | R | 4 |
| pihole | + | + R | R | + | R | 5 |
| teltonika | + | + R | R | + | R | 5 |
| zyxel_fwa | + | R | - | + | - | 1 |
| modemmanager | + | R | + | + | - | 1 |
| hilink | + | R | + | + R | - | 4 |
| fritzbox | + | + | + | + | + | 0 (own fakes) |
| mikrotik | + | + | + | + | - | 0 (own fakes) |
| omada | + | + | + | + | - | 0 (own fakes) |
| openwrt | + | + | + | + | + | 0 (own fakes) |
| opnsense | + | + | + | + | + | 0 (own fakes) |
| proxmox | + | + | + | + | - | 0 (own fakes) |
| sophos | + | + | + | + | - | 0 (own fakes) |
| unifi | + | + | + | + | + | 0 (own fakes) |

Follow-up (not part of LA34): reply files for the router and controller adapters need their reader entry points (they take
several pages at once); the existing fake servers already cover their error and empty cases.
