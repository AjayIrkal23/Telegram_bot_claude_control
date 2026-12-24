import sys
sys.path.insert(0, ".")
from vpc.common import mask
for argv in (["mysql", "-u", "root", "-pS3cretpw"], ["mysqldump", "-pS3cretpw", "db"], ["sshpass", "-p", "S3cretpw", "ssh", "x"], ["curl", "-u", "bob:S3cretpw", "https://x"],
             ["curl", "-H", "Authorization: Bearer abcdefS3cretpw", "https://x"], ["curl", "-H", "X-Api-Key: S3cretpw", "https://x"], ["psql", "postgres://u:S3cretpw@h/db"],
             ["env", "DB_PASS=S3cretpw", "node"], ["node", "--api-key=S3cretpw"], ["node", "--apiKey", "S3cretpw"], ["redis-cli", "-a", "S3cretpw"], ["rclone", "--sftp-pass", "S3cretpw"],
             ["python", "x.py", "--token", "S3cretpw"], ["openssl", "enc", "-k", "S3cretpw"], ["openssl", "rsa", "-passin", "pass:S3cretpw"], ["7z", "x", "-pS3cretpw", "a.7z"],
             ["zip", "-P", "S3cretpw", "a.zip"], ["unzip", "-P", "S3cretpw", "a.zip"], ["docker", "login", "-u", "x", "-p", "S3cretpw"], ["docker", "run", "-e", "PW=S3cretpw", "x"],
             ["gpg", "--passphrase", "S3cretpw"], ["wget", "--password=S3cretpw", "x"], ["wget", "--header=Cookie: sid=S3cretpw"], ["xfreerdp", "/p:S3cretpw", "/u:x"], ["ffmpeg", "-i", "rtsp://admin:S3cretpw@10.0.0.4/s"],
             ["ansible", "-e", "ansible_become_pass=S3cretpw"], ["lftp", "-u", "bob,S3cretpw", "h"], ["smbclient", "-U", "bob%S3cretpw", "//h/x"], ["bash", "-c", "export TOKEN=S3cretpw; run"],
             ["ldapsearch", "-w", "S3cretpw"], ["ipmitool", "-P", "S3cretpw"], ["mongo", "--eval", "db.auth('u','S3cretpw')"], ["ssh", "h", "PGPASSWORD=S3cretpw psql"], ["vncviewer", "--passwd", "S3cretpw"],
             ["java", "-Dspring.datasource.password=S3cretpw", "-jar", "x"], ["http", "x", "password=S3cretpw"], ["cloudflared", "tunnel", "run", "--token", "S3cretpw"]):
    shown = mask.command(argv)
    if "S3cret" in shown:
        print("OPEN ", shown)
