# SINERAFIL
# Sistema Informasaun Jestaun Inventáriu Pesa-Rezerva no Reparasaun — Ofisina Nerafil

Aplikasaun web Django ba jestaun inventáriu pesa-rezerva no reparasaun motór iha Ofisina Nerafil
(tesis S1 Informatika: *Dezeñu no Dezenvolvimentu ba Sistema Informasaun Jestaun Inventáriu Pesa-Rezerva no
Reparasaun iha Ofisina Nerafil Uza Framework Django*). Database no alur sistema tuir **ERD** no **flowchart** husi dosen.

## 🚀 Teknologia
- Python 3 · Django 5.2 · SQLite3
- Bootstrap 4.6.2 · jQuery · Font Awesome 5 · DataTables · Chart.js (**hotu offline** iha `main/static/main/vendor/`)
- django-crispy-forms (bootstrap4) · python-decouple · ReportLab (PDF) · openpyxl (impor Excel)

## 📁 Estrutura Projetu
```bash
Sinerafil/          # Django project configuration (settings, urls, wsgi)
config/             # Decorators (allowed_users), helper form, activity log, utility
custom/             # CATEGORY no SUPPLIER
main/               # Login (Start), layout/sidebar/navbar, static (vendor offline)
users/              # USER (ho role) no ACTIVITY_LOG
inventory/          # PART no STOCK_MOVEMENT (+ import_excel)
kios/               # Kios: faan sasán (modulu tambahan), scan QR, resibu 80mm
customers/          # CUSTOMER no EQUIPMENT
repairs/            # REPAIR no REPAIR_PART (workflow reparasaun)
report/             # Dashboard (grafiku) no Reports PDF
data/               # Excel NOTA DAVID + PDF/CSV katálogu Honda (kategoria no folin)
```
Konvensaun (hanesan projetu SJAMCI): view *function-based* iha pakote `views/`; form uza *crispy-forms*;
papél uza `@allowed_users(allowed_roles=[...])`; template extend `main/layout.html`.

## ⚙️ Instalasaun
```bash
python -m venv venv && source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                     # opsionál
python manage.py migrate
python manage.py import_excel      # impor 129 pesa-rezerva husi data/NOTA_DAVID_TILES-II.xlsx (opsionál)
python manage.py import_price_list --stock 10 --empty 8   # katálogu 90 pesa Honda: stock 10, 8 mamuk (opsionál)
python manage.py seed_demo         # utilizadór demo (admin, kaixa, mekániku, owner) + kliente/reparasaun ezemplu (opsionál)
python manage.py runserver
```
Loke http://127.0.0.1:8000/ (Start = System Login). Password hotu-hotu iha demo: `nerafil123`.
Atu kria admin rasik: `python manage.py createsuperuser` (papél otomátiku `admin`).

| Username | Role (kolun `user.role`) | Direitu asesu |
|---|---|---|
| `admin` | `admin` | Hotu: inventory (stock tama/sai), kategoria, supplier, kliente, ekipamentu, **etapa reparasaun hotu**, hamoos reparasaun, **Faan Pesa** + anula faan, reports, utilizadór, activity log |
| `kaixa` | `cashier` | **Faan Pesa** (faan sasán) no istória faan rasik; **etapa reparasaun hotu** (rejistu, diagnóstiku, hili mekániku, uza pesa, hahú, remata); kliente/ekipamentu; haree pesa-rezerva. La bele: stock tama/sai, hamoos reparasaun, anula faan, reports, utilizadór |
| `zin`, `anata`, `abosa` | `technician` | **Haree de'it** reparasaun ne'ebé hili ba nia, pesa, kliente no ekipamentu |
| `nain` | `owner` | Haree de'it (read-only): dashboard, stock, reparasaun, reports PDF no **Marjen Kategoria** |

## 🗄️ Database = ERD dosen
Tabel no kolun tuir ERD (10 tabel). Kolun **tambahan** (la iha iha ERD, presiza ba alur/fitur) marka ho ★:

| Tabel | Kolun (ERD) | ★ Tambahan |
|---|---|---|
| `user` | id, username, password, role | ★ full_name, ★ is_active |
| `activity_log` | id, user_id (FK), action, created_at | — |
| `customer` | id, name, phone | — |
| `equipment` | id, customer_id (FK), name, serial_number | ★ plate (matrikula, opsionál) |
| `category` | id, name | — |
| `supplier` | id, name, phone | — |
| `part` | id, sku, name, category_id (FK), supplier_id (FK), stock, minimum_stock, purchase_price | ★ selling_price (folin faan, default ba `unit_price`), ★ maximum_stock (alvu máximu; 0 = automátiku) |
| `repair` | id, repair_number, customer_id, equipment_id, technician_id (FK→user), status, service_cost | ★ diagnosis (etapa *Damage Diagnosis*), ★ created_at, ★ completed_at |
| `repair_part` | id, repair_id (FK), part_id (FK), quantity, unit_price | — |
| `stock_movement` | id, part_id (FK), movement_type (`in`/`out`), quantity, created_at | ★ note |

**Modulu tambahan (la iha iha ERD, la afeta 10 tabel leten):** `sale` (id, invoice_number, created_at, cashier_id→user,
customer_id→customer, discount, paid, status, note) no `sale_item` (sale_id, part_id, quantity, unit_price, purchase_price) ba **Faan Pesa**.

Relasaun: customer 1—N equipment · customer 1—N repair · equipment 1—N repair · user 1—N repair (*handles*) ·
user 1—N activity_log (*creates*) · category 1—N part · supplier 1—N part · repair 1—N repair_part ·
part 1—N repair_part · part 1—N stock_movement. Teste `SchemaTests` verifika naran tabel/kolun automátikamente.

`repair.status`: `registered` → `diagnosed` → `assigned` → `in_progress` → `completed`.

## 🔁 Flowchart dosen = alur sistema
| Flowchart | Iha sistema |
|---|---|
| Start → System Login → User Validation | `/` (login). Invalid → fila ba login ho mensajen erru; Valid → Dashboard (rejistu *Login* iha activity log) |
| Dashboard | `/Reports/dashboard/` — kartu, alerta stock mínimu, grafiku, reparasaun foun |
| Jestaun Inventáriu → Dadus Pesa-Rezerva | menu *Dadus Pesa-Rezerva* (CRUD `part`; kategoria no supplier) |
| → Stock Tama / Sai → Update Stock Quantity | menu *Stock Tama / Sai*: movimentu `in`/`out` atualiza `part.stock` (stock labele negativu) |
| Jestaun Reparasaun → Customer and Dadus Ekipamentu | menu *Dadus Kliente* no *Dadus Ekipamentu* |
| → Register New Repair | *Repairs → Reparasaun Foun* (etapa 1, admin ka kaixa) |
| → Damage Diagnosis | etapa 2 (admin ka kaixa): kolun `diagnosis` |
| → Assign Technician | etapa 3 (admin ka kaixa): `repair.technician` |
| → Pesa-Rezerva Usage → Automatic Stock Update | etapa 4 (admin ka kaixa): buka pesa → badge **STOCK HOTU** (la bele hili) / *Stock mínimu* / *Stock N*; kuantidade > stock = peringatan no butaun la ativu; `repair_part` + movimentu `out` automátiku (hasai = stock fila fali) |
| → Repair Process | etapa 5: admin ka kaixa hahú prosesu |
| → Confirm Completion | etapa 6 (admin ka kaixa): konfirma remata + `service_cost`; reparasaun sai *locked* |
| → Reports → Finish | menu *Relatóriu (PDF)*: stock, movimentu stock, reparasaun/finanseiru; invoice PDF kada reparasaun |

Pájina detallu reparasaun hatudu *stepper* 6 etapa (verde = remata, mean = etapa atuál) no botaun ba etapa tuir mai.
Ordem etapa sei loloos iha server (ex: labele uza pesa molok hili mekániku).

## 📝 Rejistu reparasaun simples (la iha pilihan)
Formuláriu *Register New Repair* de'it iha **kampu tolu**: **Naran kliente** (hakerek de'it — la iha dropdown),
**Matrikula motór (opsionál)** no **Motór (opsionál, ex: Honda Beat)**.
- Matrikula iha ona → sistema uza motór no kliente ne'ebé iha ona (na'in matrikula) no hatudu mensajen.
- Naran kliente hanesan (maiúskula la sensitivu) → uza kliente ne'ebé iha ona; la hanesan → kria kliente foun.
- Motór la iha matrikula → uza motór hanesan (naran) husi kliente ne'e; se la iha, kria foun (naran *Motór* se la hakerek).
- Kliente + motór + reparasaun rai hamutuk (transasaun ida). Telefone/dadus seluk bele troka iha menu *Dadus Kliente*.
Lista **Kliente, Ekipamentu, Reparasaun, Pesa, Movimentu, Istória Atividade, Faan** uza **paginasaun no buka iha server**
(25 kada pájina; teste ho kliente 4.000+).

## 🏷️ Kategoria pesa (tuir PDF Honda Parts Price List)
7 kategoria ho ikon husi PDF: **Engine Components, Transmission, Electrical, Frame & Suspension, Body Parts, Brake System, Maintenance Supplies**.
- `python manage.py import_price_list [--stock N]` — impor katálogu **90 pesa** husi `data/honda_parts_price_list.csv`
  (naran + modelu kompatíveis, **folin sosa no faan USD**, SKU `HND-ENG-001`…). Default stock 0 (uza *Stock Tama*); `--stock 10 --empty 8` = stock 10 kada pesa no **8 pesa mamuk** (stock 0, badge STOCK HOTU, distribui iha kategoria hotu); `--adjust` hodi ajusta pesa ne'ebé iha ona (liu husi movimentu stock). Idempotente.
- `python manage.py sync_categories` — pasa pesa tuan (ex: husi Excel) ba 7 kategoria ne'e tuir naran; kategoria tuan ne'ebé mamuk hamoos;
  pesa ne'ebé naran la klaru husik mamuk. `import_excel` uza kategoria ne'e mós.
- Lista pesa iha *filter* kategoria (butaun ikon + total) no badge kategoria; PDF orijinál iha `data/`.

## 📊 Marjen Kategoria (admin no owner)
Menu *Marjen Kategoria* (`/Reports/margin/`, PDF: *Reports → Marjen kategoria pesa*): kada kategoria hatudu
**margin lista** (folin faan vs sosa) kompara ho **alvu iha PDF** (Engine 30%, Transmission 28%, Electrical 32%, Frame & Suspension 25%,
Body Parts 35%, Brake System 30%, Maintenance Supplies 40%) ho status ✓/✗, **valór stock** (sosa/faan), **potensiál lukru**,
no **marjen realizadu** (pesa uza iha reparasaun *remata* + faan pesa iha períodu, molok diskaun) ho grafiku. Marjen = lukru ÷ folin sosa.
Filtru *Sumber pesa*: **Katálogu Honda de'it** (SKU `HND-*`) — margin sebanding loloos ho PDF (30,4% total); *Pesa hotu* inklui impor Excel ho markup aas liu.

## 🛒 Faan Pesa (modulu tambahan) — faan sasán ho scanner QR/barcode
Admin no kaixa: menu **Faan Pesa** (`/FaanPesa/`; naran menu bele troka iha `.env`: `SALES_NAME`, prefiksu invoice `SALES_PREFIX=FP`). Scanner USB (ex. Qoltec, mode keyboard: kódigu + Enter) bele lee **QR code** no barcode —
scan **SKU** pesa, sasán tama iha karrinhu ho bip; ka buka tuir naran. Diskaun, **osan selu (osan kontante, USD) no osan fila** ho
butaun lalais (Osan Pas, $1…$100); stock sai automátiku (`stock_movement` tipu `out`); **resibu 80mm** (printer thermal)
no **fatura PDF A5**; istória faan (kaixa haree rasik nian; admin haree hotu no bele anula → stock fila fali).
Faan tama iha relatóriu finanseiru no dashboard (rendimentu + lukru).

**Etiketa QR**: *Dadus Pesa-Rezerva → Imprime Etiketa QR* (PDF A4, QR husi SKU + naran + folin; `?type=code128` ba barcode linear;
detallu pesa: *Etiketa QR ×12*). Kole etiketa iha sasán, depois scan iha Faan Pesa.

## 👷 Rekapitulasaun no Saláriu Mekániku (modulu tambahan)
- Mekániku ne'ebé login haree de'it **Rekapitulasaun no Saláriu** (`/Repairs/recap/`): reparasaun remata kada fulan, total *folin servisu* no saláriu ne'ebé na'in ofisina fó. Menu mekániku: Painél, Rekapitulasaun, Reparasaun Hau-nian.
- **Na'in ofisina (owner)** mak fó saláriu (`/Repairs/salary/`, tabela ★ `salary`); admin haree de'it.

## 📦 Kontrolu Stock (mínimu / ROP / máximu) — standar inventáriu ofisina

| Konseitu | Formula |
|---|---|
| Konsumu mediu/loron | sai neto (la inklui *Ajustamentu*, hasai retorna/anula) ÷ loron (`DEMAND_WINDOW_DAYS`, default 90; sistema foun uza períodu badak, mínimu 7) |
| **Mínimu** (stock seguransa) | input iha form pesa |
| **ROP** (pontu pedidu) | mínimu + konsumu/loron × `REORDER_LEAD_TIME_DAYS` (14) |
| **Máximu** | `maximum_stock`; se 0 → ROP + konsumu × `REORDER_COVER_DAYS` (30); la iha konsumu → 4 × mínimu |
| Sugestaun pedidu | máximu − stock |
| ABC | 80% / 15% / 5% husi valór konsumu |

Status: **STOCK HOTU** (0) · **KRITIKU** (≤ mínimu) · **PRESIZA PEDIDU** (≤ ROP) · **NORMÁL** · **SOBRA** (> máximu).
- Lista pesa: filtru status (`?s=action|out|critical|reorder|ok|over`), kolun Min/ROP/Max, status, ABC.
- Detallu pesa: kartu "Kontrolu stock" (loron sufisiente, sugestaun pedidu).
- **Reorder** (`/Inventory/reorder/`, admin + owner): pesa presiza pedidu fahe tuir supplier, total folin, PDF draf order.
- Badge sidebar + dashboard; avizu bainhira stock sai (movimentu, reparasaun, Faan Pesa) to'o ROP.
- `python manage.py recommend_minimum [--safety-days 7] [--apply]` rekomenda mínimu husi istória.
- Konfigurasaun iha `.env`: `REORDER_LEAD_TIME_DAYS`, `REORDER_COVER_DAYS`, `DEMAND_WINDOW_DAYS`.

## 🧮 Kálkulu
- `Total reparasaun = service_cost + Σ (quantity × unit_price)`
- `Lukru estimadu = service_cost + Σ ((unit_price − part.purchase_price) × quantity)`
- Faan Pesa: `Total = Σ (quantity × unit_price) − diskaun`; `Osan fila = osan selu − total`; `Lukru = Σ ((unit_price − purchase_price) × quantity) − diskaun`.
- Dashboard no relatóriu finanseiru uza de'it reparasaun ho status `completed` no faan `completed`.

## 🧪 Teste
`python manage.py test` — kobre skema ERD, alur 6 etapa, stock automátiku, papél (admin/technician/owner), login,
activity log, faan pesa (scan, osan fila, anula, papél kaixa), rejistu lalais (matrikula opsionál, kliente foun, duplikadu) ho dadus rihun-rihun, no PDF/etiketa.

## 📝 Nota
- Folin sosa husi Excel (Rupiah) konverte ba USD ho kursu `KURS_RUPIAH_PER_USD` (default 16000;
  `python manage.py import_excel --kurs 15500`). Supplier = `NOTA DAVID`.
- Naran/enderesu/telefone ofisina iha kop PDF: troka iha `.env` (`SHOP_*`).
- Tabel `user` la iha `last_login` (tuir ERD), no Django admin site la uza.
- Molok produsaun: troka `SECRET_KEY`, `DEBUG=False`, `ALLOWED_HOSTS`, no `python manage.py collectstatic`.
