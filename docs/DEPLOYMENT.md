# Hostovanje na Hetzneru sa sopstvenim domenom

Ceo postupak traje oko sat vremena. Na kraju sajt radi na `https://tvojdomen.rs`,
ima automatski TLS sertifikat i rate limiting, a izmene kataloga traže admin ključ.

```
internet ──443──▶ Caddy ──/api/*──▶ api (FastAPI) ──▶ db (Postgres)
                    └────────/*───▶ frontend (nginx)
```

Port spolja objavljuje samo Caddy. Baza i aplikacija nisu dostupne sa interneta.

---

## 1. Kupi domen

Bilo koji registrar radi. Za `.rs` domen treba ti registrar ovlašćen kod RNIDS-a
(spisak je na rnids.rs). Za `.com`/`.org`/`.eu` su dobri Cloudflare Registrar
(prodaje po nabavnoj ceni), Porkbun ili Namecheap.

DNS još ne podešavaš, za to ti treba IP servera iz koraka 2.

## 2. Napravi server na Hetzneru

U [Hetzner Cloud Console](https://console.hetzner.cloud):

1. **New project → Add server**
2. **Location:** Falkenstein ili Nuremberg (najbliže Srbiji)
3. **Image:** Ubuntu 24.04 ili 26.04 (LTS izdanja)
4. **Type:** Shared Resources → Regular Performance.
   - **CPX02** (1 vCPU, 1 GB RAM) je dovoljan za rad aplikacije, ali samo uz swap
     iz koraka 4. Bez swapa `docker compose --build` može da ostane bez memorije
     dok gradi frontend.
   - **CPX12** (2 GB RAM) je udobniji izbor, i build na njemu prolazi bez muke.

   Kasnije možeš preći na jači tip jednim klikom (**Rescale**). Ako tada izabereš
   „CPU and RAM only”, disk ostaje isti i možeš se vratiti nazad.
5. **SSH key:** dodaj svoj javni ključ. Ako ga nemaš, napravi ga na laptopu:
   ```bash
   ssh-keygen -t ed25519
   ```
   pa nalepi sadržaj fajla `~/.ssh/id_ed25519.pub`. **Ne biraj prijavu lozinkom.**
6. **Firewalls → Create firewall** i dozvoli samo ove ulazne portove:
   | Protokol | Port | Izvor |
   |---|---|---|
   | TCP | 22 | tvoja IP adresa (ili svuda, ako nemaš fiksnu) |
   | TCP | 80 | svuda |
   | TCP | 443 | svuda |
   | UDP | 443 | svuda |

   Hetzner firewall radi ispred servera, pa ga Docker ne može zaobići. Ovo je
   važno: Docker sam otvara portove i preskače `ufw` na serveru.
7. **Backups:** uključi ih (+20% cene). To su dnevni snimci celog diska.

Zapiši IPv4 adresu servera.

## 3. Usmeri domen na server

Kod registrara, u DNS podešavanjima:

| Tip | Ime | Vrednost |
|---|---|---|
| A | `@` | IPv4 servera |
| AAAA | `@` | IPv6 servera (opciono) |

Dodaj i `CNAME www → tvojdomen.rs`. Caddy `www.tvojdomen.rs` trajno
preusmerava na `tvojdomen.rs` i dobija sertifikat i za njega.

Proveri sa laptopa (može da potraje nekoliko minuta):
```bash
nslookup tvojdomen.rs
```
Adresa u odgovoru mora biti IP servera **pre** koraka 6, inače Caddy ne može da
dobije sertifikat.

## 4. Pripremi server

```bash
ssh root@IP_SERVERA
```

```bash
apt update && apt upgrade -y
apt install -y ca-certificates curl git unattended-upgrades fail2ban
dpkg-reconfigure -plow unattended-upgrades   # automatske bezbednosne zakrpe
curl -fsSL https://get.docker.com | sh
```

Dodaj 2 GB swapa. Na serveru sa 1 GB RAM-a (CPX02) ovo je obavezno, a na većem
ne smeta:
```bash
fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile
echo '/swapfile none swap sw 0 0' >> /etc/fstab
sysctl -w vm.swappiness=10 && echo 'vm.swappiness=10' > /etc/sysctl.d/99-swap.conf
free -h   # "Swap" treba da pokaže 2.0Gi
```

Napravi korisnika za aplikaciju i isključi root prijavu:
```bash
adduser --disabled-password --gecos "" deploy
usermod -aG docker deploy
mkdir -p /home/deploy/.ssh && cp ~/.ssh/authorized_keys /home/deploy/.ssh/
chown -R deploy:deploy /home/deploy/.ssh && chmod 700 /home/deploy/.ssh

sed -i 's/^#\?PermitRootLogin.*/PermitRootLogin no/; s/^#\?PasswordAuthentication.*/PasswordAuthentication no/' /etc/ssh/sshd_config
systemctl restart ssh
```

**Pre nego što zatvoriš ovu sesiju**, u novom terminalu proveri da prijava radi:
```bash
ssh deploy@IP_SERVERA
```

## 5. Postavi aplikaciju

Kao `deploy`:
```bash
git clone https://github.com/TVOJ_NALOG/SciConnect.git
cd SciConnect
cp .env.production.example .env.production
chmod 600 .env.production
```

Generiši tajne:
```bash
echo "POSTGRES_PASSWORD=$(openssl rand -base64 36 | tr -d '/+=')"
echo "APP_ADMIN_TOKEN=$(openssl rand -base64 48 | tr -d '\n')"
```

Otvori `.env.production` (`nano .env.production`) i popuni `SITE_DOMAIN`,
`POSTGRES_PASSWORD` i `APP_ADMIN_TOKEN`.

**Admin token sačuvaj u menadžeru lozinki.** Bez njega ne možeš da menjaš katalog.

## 6. Pokreni

```bash
docker compose -f compose.prod.yaml --env-file .env.production up -d --build
docker compose -f compose.prod.yaml --env-file .env.production logs -f caddy api
```

U logu treba da vidiš:
- `certificate obtained successfully` od Caddy-ja
- `Writes require the X-Admin-Token header` od API-ja

Ako API odbije da se pokrene sa `Refusing to start in 'production'`, poruka
navodi tačno koje podešavanje nedostaje ili nije bezbedno.

## 7. Proveri

```bash
D=https://tvojdomen.rs
curl -s -o /dev/null -w "%{http_code}\n" $D/                                   # 200
curl -s -o /dev/null -w "%{http_code}\n" $D/api/v1/catalog/institutions        # 200
curl -s -o /dev/null -w "%{http_code}\n" -X DELETE $D/api/v1/catalog/institutions/1   # 401
curl -s -o /dev/null -w "%{http_code}\n" $D/docs                               # 404
```

U browseru otvori sajt. Na početnoj strani klikni **Try it**, pa
**Sign in as admin** i unesi admin ključ. Ključ ostaje zapamćen dok ne zatvoriš
tab. **Browse as guest** otvara istu aplikaciju samo za čitanje.

Spoljne provere zaglavlja i TLS-a:
- https://securityheaders.com (očekuj ocenu A)
- https://www.ssllabs.com/ssltest (očekuj ocenu A ili A+)

---

## Kontrolisani release i oporavak

Za rucno odobravanje, verifikaciju CI SHA, pinovane Docker slike, backup
pre migracije i operator rollback pogledaj [RELEASE.md](RELEASE.md).
Novi workflow radi samo na rucni poziv; merge ne deployuje sajt.

## Održavanje

**Nova verzija (SAMO rucni legacy rezim, pre prvog odobrenog release-a):**
```bash
cd ~/SciConnect && git pull
docker compose -f compose.prod.yaml --env-file .env.production up -d --build
```
Migracije baze se u tom starom rezimu pokrecu same pri startu API-ja.

**VAZNO: nakon PR #11 digest-pinned release-a, NE pokretati prethodnu
komandu niti obican `up -d api` bez overlay-a.** One mogu zameniti
odobrene slike starim lokalnim buildom i startovati nekompatibilne Alembic
migracije. Za naredni deploy, promenu konfiguracije i rollback koristiti
iste odobrene release digest-e i overlay prema [RELEASE.md](RELEASE.md).
Povratak na legacy verziju nakon nove migracije moze zahtevati zaseban,
odobren restore baze, nije automatski siguran.

**Promena admin ključa u legacy rezimu** (npr. ako je procurio): upiši novi u `.env.production`, pa:
```bash
docker compose -f compose.prod.yaml --env-file .env.production up -d api
```
Ova komanda je **samo za legacy instalaciju pre digest release-a**.
Nakon kontrolisanog release-a koristi pinovanu API sliku i release overlay,
bez automatske migracije; postupak je u [RELEASE.md](RELEASE.md).
Stari ključ prestaje da važi posle ponovnog podizanja API-ja.

**Rezervna kopija baze** (pored Hetzner snimaka). Dodaj u `crontab -e`:
```
0 3 * * * cd /home/deploy/SciConnect && docker compose -f compose.prod.yaml --env-file .env.production exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB"' | gzip > /home/deploy/backup-$(date +\%a).sql.gz
```
Tako se čuva poslednjih 7 dana. Povremeno prebaci neku kopiju van servera.

**Vraćanje iz kopije:** ne vracaj dump direktno u bazu koja vec sadrzi
podatke: to moze da izazove konflikt, duplikate ili parcijalan restore.
Za bezbednu vezbu na izolovanom PostgreSQL-u i plan kontrolisanog vracanja
pogledaj [RELEASE.md](RELEASE.md). Stare SQL.GZ kopije najpre testiraj na
praznoj staging bazi, ne na produkciji.

---

## Šta je zaštićeno, i kako

| Pretnja | Zaštita |
|---|---|
| Neko briše ili menja katalog | Svaki POST/DELETE traži `X-Admin-Token`, a poređenje radi u konstantnom vremenu. API ne može da se pokrene u produkciji bez tokena od bar 32 znaka. |
| Pogađanje admin ključa | Ključ se proverava na `/api/v1/auth/check`, sa posebnim limitom od 5 pokušaja u minuti po IP adresi. Pogrešni pokušaji se beleže u log. |
| Gost menja podatke | Gost ne vidi formulare ni dugmad za brisanje, ali to je samo prikaz. Server odbija svaki upis bez ključa (401), bez obzira šta je u browseru. |
| Skripta zatrpava API | Ograničenje po IP adresi, posebno za čitanje (120/min), upis (20/min) i geokodiranje (10/min), sa `Retry-After` u odgovoru. |
| Lažiranje IP adrese radi zaobilaženja limita | `X-Forwarded-For` se čita tačno jedan skok duboko (Caddy). Zaglavlje koje pošalje klijent se ignoriše. |
| Ogromno telo zahteva | 256 KB u API-ju, 1 MB tvrda granica u Caddy-ju (važi i za chunked telo). |
| Prisluškivanje | Samo HTTPS. HTTP se preusmerava (308), a HSTS važi godinu dana. |
| XSS, clickjacking | Stroga CSP na stranici, `default-src 'none'` na API-ju, `X-Frame-Options: DENY`. |
| Napad na bazu spolja | Port 5432 se ne objavljuje, a Hetzner firewall propušta samo 22/80/443. |
| Mapa endpointa za napadača | `/docs` i `/openapi.json` su isključeni u produkciji, i blokirani na Caddy-ju. |
| Pogrešna konfiguracija | API odbija start sa `*` u CORS-u ili hostovima, sa HTTP origin-om, sa SQLite-om ili bez tokena. |
| Napadi na SSH lozinkom | Prijava samo ključem, root prijava je isključena, a fail2ban blokira pokušaje. |

### Poznata ograničenja

- **Brojači limita žive u memoriji procesa.** Zato API radi sa jednim workerom.
  Restart briše brojače. Za više instanci bi trebao Redis.
- **Jedan admin ključ za sve.** Nema korisničkih naloga ni zapisa o tome ko je šta
  promenio. Ako više ljudi uređuje katalog, sledeći korak je pravi login sistem.
- **`www` zahteva CNAME zapis.** Bez njega glavni sajt i dalje radi, ali Caddy
  u logu stalno ponavlja pokušaj da dobije sertifikat za `www`.



### Prelazak sa demo na stvarne podatke

Ne pokretati čišćenje bez proverenog backupa. Zaustaviti sve upise tokom održavanja,
proveriti APP_SEED_ON_STARTUP=false i pokrenuti
`python -m app.seed --demo-only --dry-run`. Prikazuje ciljnu bazu, broj redova,
ustanove za brisanje i izmenjene demo ustanove koje se čuvaju. Nakon provere
pokrenuti `python -m app.seed --demo-only --backup-verified` i ukucati prikazani
identifikator baze. Brišu se samo prepoznate neizmenjene demo ustanove i njihovi
pripadajući zapisi. Deljeni tipovi i mikroorganizmi se namerno čuvaju jer stari seed nema pouzdano
poreklo zapisa. Predlozi proizvođača/modela koji odgovaraju demo instrumentima
brišu se samo ako ih nijedan preostali instrument ne koristi; ostali predlozi ostaju. Izmenjene demo ustanove pregledati
ručno. Ne koristiti --reset na produkciji.

Za potpuno prazan katalog, samo ako je baza i dalje identična originalnom demo
seed-u, dodati `--include-reference-data` i pri dry-run i pri izvršavanju.
Ovaj režim mora biti prvi korak: nakon selektivnog brisanja više nije moguće
potvrditi kompletan originalni demo snapshot.
Komanda odbija brisanje ako postoji bilo kakav dodatni ili izmenjeni zapis.
Za mešovitu bazu ostaje bezbedniji podrazumevani režim koji čuva deljene tipove,
mikroorganizme i predloge koji nisu prepoznati kao nekorišćeni demo unosi.
Tokom stvarnog brisanja PostgreSQL zaključava tabele za upis i ponovo proverava
izveštaj. Potvrda backupa je odgovornost operatera; komanda sama ne testira restore.

Demo istraživači više nemaju izmišljene ORCID identifikatore. Čišćenje i dalje
prepoznaje stare demo identifikatore. Migracija 09 normalizuje i www ORCID URL-ove,
uključujući baze na kojima je već primenjena migracija 07 ili 08. Ako pronađe
identične ORCID identitete, migracija se zaustavlja bez spajanja zapisa; operater
mora da proveri prijavljene ID-jeve pre ponovnog pokretanja.


### Referentni predlozi instrumenata (5. decembar 2026.)

Lista koju je dostavio katalog tim (50 proizvođača, 30 dvojezičnih tipova i
90 modela) nalazi se u `frontend/src/instrumentReference.ts`. Ne zavisi od
seed podataka niti predstavlja fizičke instrumente neke ustanove. Predlozi se
spajaju sa postojećim vrednostima; slobodan unos ostaje dostupan. Izbor novog
referentnog tipa otvara postojeći obrazac za dodavanje tipa, uz eksplicitnu
potvrdu administratora. Svi modeli su dostupni nezavisno od proizvođača/tipa.
Ova lista ostaje dostupna i nakon čišćenja demo podataka. Pre čišćenja koristiti
postojeći dry-run i proverenu rezervnu kopiju; izmene ne pokreću čišćenje.


Ako postoje stvarni zapisi, postoji i opcioni režim `--unused-reference-data`:

```sh
python -m app.seed --demo-only --unused-reference-data --dry-run
# Tek nakon pregleda kandidata i verifikacije rezervne kopije:
python -m app.seed --demo-only --unused-reference-data --backup-verified
```

Ovaj režim zadržava referentne zapise koje koriste preostale ustanove, analize
ili kataloški predlozi. Kandidati moraju odgovarati originalnim seed vrednostima
(naziv i opis, odnosno naučni i uobičajeni naziv). Izmenjene i nove vrednosti
ostaju. Zbog nedostatka istorijskog porekla, identičan ručno unet nekorišćen
zapis ne može se automatski razlikovati od seed zapisa: operator mora pregledati
listu kandidata i odustati ako je poreklo nejasno. Ne kombinovati režim sa
`--include-reference-data`. Kao i ranije, produkcijski backup, isključeno
automatsko seedovanje i eksplicitna potvrda ciljne baze su obavezni.

Revizija `20261205_10` dodaje nullable generaciju vezama; postojeće veze se ne
menjaju. Novi Undo koristi uslovno brisanje samo konkretne generacije veze.
Pri neslaganju API vraća 409 bez uklanjanja zamenske veze. Pre puštanja novog
frontenda primeniti migraciju i novi API; stariji API ne vraća generaciju i
frontend tada ne nudi Undo.
