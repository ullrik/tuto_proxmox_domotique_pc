# tuto_proxmox_domotique_pc
Mise en place du serveur domotique sur pc

## BIOS
Advanced → System Options

Activer : 

☑ Virtualization Technology (VTx)

et/ou

☑ Virtualization Technology for Directed I/O (VT-d)


Advanced → Secure Boot Configuration

UEFI        → OUI ✅

Legacy/CSM  → NON ✅

Secure Boot → NON ✅

Ce qui nous intéresse surtout est de privilégier UEFI plutôt que Legacy.


Advanced → Boot Options

USB Storage Boot : Enabled ✅

Ça nous servira pour démarrer la clé USB d'installation Proxmox.


## Import 
```txt
# installer et détecter les sondes matérielles
apt update && apt install -y lm-sensors
sensors-detect # /!\ coretemp par défaut (NO),

```

## Configuration 

### Température CPU
```txt
apt install upower
```

### Batterie
```txt
apt install upower
```

#### Remonté batterie via MQTT (pour HA)
```txt
apt install mosquitto-clients -y
apt install python3-paho-mqtt -y
```
```txt
mkdir -p /opt/proxmox-battery
```
Après avoir repris les fichiers du repertoire proxmox-battery
```txt
mkdir -p /opt/proxmox-battery
chmod 600 /opt/proxmox-battery/config.json
chmod 755 /opt/proxmox-battery/battery_mqtt.py
```
Après avoir repris le fichier proxmox-battery.service dans /etc/systemd/system/proxmox-battery.service
```txt
systemctl daemon-reload
systemctl enable --now proxmox-battery.service
systemctl status proxmox-battery.service
journalctl -u proxmox-battery.service -f
```

### Notification au boot
Dans un répertoire "scripts" :
```txt
nano send-telegram.sh
```
```txt
#!/bin/bash
# Récupére le message en paramètre. Si pas de paramètre, message type

MESSAGE="Notification"
if [ $# -gt 0 ]; then
    MESSAGE=$1
#else
    #echo "Your command line contains no arguments"
fi
TOKEN=XXXXXXXX:YYYYYYYYYYYYYYYYYYYYYYYY
CHAT_ID=ZZZZZZZZZZZZ
URL="https://api.telegram.org/bot$TOKEN/sendMessage"
curl -s -X POST $URL -d chat_id=$CHAT_ID -d text="$MESSAGE"
```
Ensuite dans systemd/system :
```txt
nano notification-boot.service
```
```txt
[Unit]
Description=Send Telegram message at boot
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
ExecStartPre=/bin/sleep 10
ExecStart=/bin/bash /PATH/scripts/send-telegram.sh "Démarrage : OK"
RemainAfterExit=yes

[Install]
WantedBy=multi-user.target

```
Pour l'activer : 
```txt
systemctl daemon-reload
systemctl start notification-boot.service
ystemctl enable notification-boot.service
```

### Notification à la connexion SSH 
Dans un répertoire "scripts" :
```txt
nano send-telegram.sh
```
```txt
#!/bin/bash

if [ "$PAM_TYPE" = "open_session" ]; then
    MSG="🔐 Nouvelle connexion SSH
User: $PAM_USER
IP: $PAM_RHOST
Host: $(hostname)
Date: $(date)"

    TOKEN=XXXXXXXX:YYYYYYYYYYYYYYYYYYYYYYYY
    CHAT_ID=ZZZZZZZZZZZZ
    URL="https://api.telegram.org/bot$TOKEN/sendMessage"

    /usr/bin/curl -s -X POST $URL -d chat_id=$CHAT_ID -d text="$MSG"
fi
```
Creer un premier fichier qui sera dans la référence PAM
```txt
nano /PATH/scripts/ssh-login-notify.sh
```
```txt
#!/bin/bash

# Ne traiter que les ouvertures de session
[ "$PAM_TYPE" = "open_session" ] || exit 0

# Informations de connexion
UTILISATEUR="${PAM_USER:-Inconnu}"
IP="${PAM_RHOST:-Locale ou inconnue}"
DATE=$(date '+%d/%m/%Y à %H:%M:%S')
SERVEUR=$(hostname)

# Construction du message
MESSAGE="🔐 Connexion SSH sur Proxmox

Serveur : ${SERVEUR}
Utilisateur : ${UTILISATEUR}
Adresse IP : ${IP}
Date : ${DATE}"

# Envoi Telegram en arrière-plan
/PATH/scripts/send-telegram_ssh.sh "$MESSAGE" >/dev/null 2>&1 &

exit 0
```
Puis : 
```txt
chmod 700 /Path/scripts/ssh-login-notify.sh
```
Activer la notification dans PAM

conserve une copie du fichier original de pam sshd
```txt
cp /etc/pam.d/sshd /etc/pam.d/sshd.bak
```
Dans pam sshd
```txt
nano /etc/pam.d/sshd
```
Aprés la ligne : @include common-session. Ajoute juste en dessous :
```txt
# Notification Telegram à chaque connexion SSH
session optional pam_exec.so seteuid /PATH/scripts/ssh-login-notify.sh
```
Controler :
```txt
grep -i "^UsePAM" /etc/ssh/sshd_config
```
Il faut avoir : UsePAM yes
Pour tester faire : 
```txt
PAM_TYPE=open_session \
PAM_USER=root \
PAM_RHOST=192.168.1.50 \
/PATH/scripts/ssh-login-notify.sh
```

### Backup Externe
#### Montage
Brancher le disque externe en USB 
1. Identification du disque USB
```txt
lsblk -o NAME,SIZE,MODEL,SERIAL,FSTYPE,LABEL,UUID,MOUNTPOINTS
blkid
ls -l /dev/disk/by-id/ | grep -E 'usb|USB'
```
2. Monter temporairement le disque
```txt
# Créer le point de montage :
mkdir -p /mnt/backup-usb
# Monter le disque USB (UUID via lsblk -o NAME,SIZE,MODEL,SERIAL,FSTYPE,LABEL,UUID,MOUNTPOINTS) :
mount -t exfat UUID=XXXX-XXXX /mnt/backup-usb
# Vérifier le montage :
df -h /mnt/backup-usb
# Vérifier le contenu du disque :
ls -lah /mnt/backup-usb
```
3. Configurer le montage automatique
```txt
# Sauvegarder le fichier fstab :
cp /etc/fstab /etc/fstab.bak-$(date +%F)
# Ajouter le disque USB au démarrage (UUID via lsblk -o NAME,SIZE,MODEL,SERIAL,FSTYPE,LABEL,UUID,MOUNTPOINTS) :
echo 'UUID=XXXX-XXXX /mnt/backup-usb exfat defaults,nofail,x-systemd.device-timeout=10 0 0' >> /etc/fstab
# /!\ Le paramètre nofail est important : Proxmox pourra démarrer normalement même si le disque USB est débranché.
# Vérifier la configuration (/!\ a ne pas être dans le repertoire /mnt/backup-usb)
umount /mnt/backup-usb 
systemctl daemon-reload
mount -a
# Vu du disque et confirme le bon montage automatique
df -h /mnt/backup-usb
```


#### Proxmox 
Prérequis : 

Etape Montage
```txt
mkdir -p /mnt/backup-usb/Proxmox
```
1. Données :
Elle doivent être fabriqué par Proxmox directement et via le script dans systemctl.

Pour proxmox-config (via systemctl) :
```txt
rsync -rltvh --info=progress2 \
  --no-owner --no-group --no-perms \
  /mnt/data/backups/proxmox-config/ \
  /mnt/backup-usb/Proxmox/
```
Pour proxmox (via l'interface graphique)
```txt
rsync -rltvh --info=progress2 \
  --no-owner --no-group --no-perms \
  /mnt/data/backups/proxmox/ \
  /mnt/backup-usb/Proxmox/
```
/!\ renommer les fichiers coté /mnt/backup-usb/Proxmox/ ;)

#### Immich 
Prérequis : 

Etape Montage
```txt
mkdir -p /mnt/backup-usb/Immich
```
1. Préparer Immich :
Arrêter temporairement les deux services Immich, sans arrêter PostgreSQL ni Redis :
```txt
pct exec 100 -- systemctl stop immich-web.service immich-ml.service
# Vérifie leur état :
pct exec 100 -- systemctl status immich-web.service immich-ml.service --no-pager
# Les deux services doivent apparaître comme inactive (dead).
```
2. Copie des données :
```txt
rsync -rltvh --info=progress2 \
  --no-owner --no-group --no-perms \
  /mnt/data/immich/ \
  /mnt/backup-usb/Immich/
```
3. Controler :
```txt
# Taille réel des backups :
du -sh --apparent-size /mnt/data/immich
du -sh --apparent-size /mnt/backup-usb/Immich
```
Contrôler l'epsace utilisé et restant sur le disque backup : 
```txt
df -h /mnt/backup-usb
```
Vérifier l'intégrité de la copie (/!\ assez long) : 
```txt
rsync -rclnvi \
  --no-owner --no-group --no-perms \
  /mnt/data/immich/ \
  /mnt/backup-usb/Immich/
```
##### Complément
Sauvegarder la configuration Immich
```txt
mkdir -p /mnt/backup-usb/Immich/configuration

pct pull 100 /opt/immich/.env /tmp/immich.env
pct config 100 > /mnt/backup-usb/Immich/configuration/lxc-100.conf
tar -czf /mnt/backup-usb/Immich/configuration/immich-env.tar.gz -C /tmp immich.env

rm -f /tmp/immich.env
```
conserver les définitions des services systemd
```txt
mkdir -p /mnt/backup-usb/Immich/configuration/systemd

pct exec 100 -- tar czf - \
  -C /etc/systemd/system \
  immich-web.service \
  immich-ml.service \
  > /mnt/backup-usb/Immich/configuration/systemd/immich-services.tar.gz
```
et controler : 
```txt
gzip -t /mnt/backup-usb/Immich/configuration/immich-env.tar.gz
gzip -t /mnt/backup-usb/Immich/configuration/systemd/immich-services.tar.gz
```
Remettre le service Immich actif : 
```txt
pct exec 100 -- systemctl start immich-ml.service immich-web.service
pct exec 100 -- systemctl status immich-web.service immich-ml.service --no-pager
pct exec 100 -- systemctl is-active postgresql@16-main.service redis-server.service
```
Demonter le disque externe (/!\ a ne pas être dans le repertoire /mnt/backup-usb) : 
```txt
sync
umount /mnt/backup-usb
# Controler les disques toujours présent
lsblk -o NAME,SIZE,MODEL,SERIAL,FSTYPE,LABEL,UUID,MOUNTPOINTS
# Pour vraiment le stopper ensuite (désactiver le disque via le noyau Linux) :
echo 1 > /sys/block/sdb/device/delete
```


### Autres
Désactivation du Bluetooth. Depuis le BIOS (F10) :

1. Dans Security > Built-In Device Options (en bas).

2. Cherche une ligne Bluetooth, Wireless LAN ou Embedded WLAN/Bluetooth. Et le mettre sur Disable.
(Optionnel) 

Coté Linux/Proxmox :
```txt
rfkill block bluetooth
# Pour controler (Soft blocked: yes)
rfkill list bluetooth
```

Vérifier que les sauvegardes PostgreSQL sont exploitables :
```txt
for f in /mnt/data/immich/backups/*.sql.gz; do
  echo "Vérification : $(basename "$f")"
  gzip -t "$f" && echo "OK" || echo "ERREUR"
done
```

## Backup
### Proxmox
| Planification| Sélection| Rétention|
|:----------|:----:|------:|
| Mensuel (1er du mois, 00:00) | ex : 110 – AdGuard Home | keep-last=2 | 
| Quotidien 21:00 | LXC 100 – Immich, VM 103 – Home Assistant et LXC 101 | keep-last=3 | 

ex : https://domo.rem81.com/index.php/2026/08/01/proxmox-backup-server-ma-strategie-de-sauvegarde-jobs-retention-stockage/
### Proxmox configuration (système)
/!\ On part du principe que la sauvegarde est sur un 2ème disque dur.
Sur ce disque qui est monté dans /mnt/data créer le repertoire "backups" et dedans le repertoire "proxmox-config"
```txt
cd /mnt/data
mkdir backups
mkdir backups/proxmox-config
```
Création d'un script dans le répertoire root (de proxmox)
Au préalable créer un répertoire scripts. 
```txt
nano /PATH/scripts/backup-proxmox-config.sh
```
et le contenu : 
```bash
#!/bin/bash
set -euo pipefail

BACKUP_DIR="/mnt/data/backups/proxmox-config"
DATE=$(date +%F)

mkdir -p "$BACKUP_DIR"

tar -czf "$BACKUP_DIR/proxmox-config-$DATE.tar.gz" \
  /etc/pve \
  /etc/network/interfaces \
  /etc/hosts \
  /etc/hostname \
  /etc/resolv.conf \
  /etc/fstab

# Supprime les sauvegardes de plus de 30 jours
find "$BACKUP_DIR" -type f -name "proxmox-config-*.tar.gz" -mtime +30 -delete
```
et pour l'executer : 
```txt
chmod 700 /PATH/scripts/backup-proxmox-config.sh
```

#### Mise en place d'un service systemd
Partie 1 : le service 
```txt
nano /etc/systemd/system/backup-proxmox-config.service
```
avec : 
```bash
[Unit]
Description=Sauvegarde de la configuration Proxmox
RequiresMountsFor=/mnt/data/backups
After=pve-cluster.service

[Service]
Type=oneshot
ExecStart=/PATH/scripts/backup-proxmox-config.sh
```
Partie 2 : le timer
```txt
nano /etc/systemd/system/backup-proxmox-config.timer
```
avec : 
```bash
[Unit]
Description=Sauvegarde quotidienne de la configuration Proxmox

[Timer]
OnCalendar=*-*-* 05:30:00
Persistent=true
RandomizedDelaySec=5m
Unit=backup-proxmox-config.service

[Install]
WantedBy=timers.target
```
Partie 2 : l'activation
```txt
systemctl daemon-reload
systemctl enable --now backup-proxmox-config.timer
systemctl start backup-proxmox-config.service
```
Commande utile : 
```txt
# Le status du service
systemctl status backup-proxmox-config.service
# Information sur la prochaine exécution
list-timers backup-proxmox-config.timer
# Log de l'exécution
journalctl -u backup-proxmox-config.service
# Controler si un nouveau fichier est bien présent
ls -lh /mnt/data/backups/proxmox-config/
```
