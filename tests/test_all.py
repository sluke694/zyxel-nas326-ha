import re, pathlib, asyncssh, pytest, subprocess
from homeassistant import config_entries
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry
from custom_components.zyxel_nas326.const import DOMAIN
from custom_components.zyxel_nas326.parser import build_command
S=(pathlib.Path(__file__).parent/"smart.txt").read_text()
i=S.index("~ # smartctl -i -H -A /dev/sdb"); A=S[:i]; B=S[i:]
SB="smartctl 6.3\nDevice is in STANDBY mode, exit(2)\n"
def out(raid="[2/2] [UU]",a=A,b=B):
    return f"""@@mdstat
Personalities : [raid1]
md2 : active raid1 sda3[0] sdb3[1]
      3902886720 blocks super 1.2 {raid}

md0 : active raid1 sda1[0] sdb1[1]
      1997760 blocks super 1.2 [2/2] [UU]
@@df
Filesystem 1K-blocks Used Available Use% Mounted on
/dev/md0 1900000 158000 1700000 9% /firmware/mnt/sysdisk
/dev/md2 3865470566 1717986918 2147483648 45% /i-data/1b897706
/dev/md2 3865470566 1717986918 2147483648 45% /usr/local/apache/htdocs/desktop,/pkg
@@meminfo
MemTotal:         510728 kB
MemFree:           15004 kB
Buffers:           22928 kB
Cached:           200000 kB
@@loadavg
0.15 0.31 0.32 7/171 14292
@@uptime
860000.12 1.0
@@temp
73327
@@disk sda
{a}
@@disk sdb
{b}
@@end
"""
class Srv(asyncssh.SSHServer):
    def begin_auth(self,u): return True
    def password_auth_supported(self): return True
    def validate_password(self,u,p): return u=="root" and p=="pw"
@pytest.fixture(autouse=True)
def _e(enable_custom_integrations, socket_enabled): yield
async def server(state,key,port=0,algs=None):
    async def h(p):
        state["cmd"]=p.command; state["cmds"]=state.get("cmds",[])+[p.command]; p.stdout.write(state["wake"] if p.command==build_command(["sdb"]) else state["out"]); p.exit(0)
    return await asyncssh.create_server(Srv,"127.0.0.1",port,server_host_keys=[key],process_factory=h,signature_algs=algs) if algs else await asyncssh.create_server(Srv,"127.0.0.1",port,server_host_keys=[key],process_factory=h)
async def test_all(hass):
    st={"out":out()}; key=asyncssh.generate_private_key("ssh-rsa")
    s=await server(st,key); port=s.sockets[0].getsockname()[1]
    async def flow(pw):
        r=await hass.config_entries.flow.async_init(DOMAIN,context={"source":"user"})
        return await hass.config_entries.flow.async_configure(r["flow_id"],{"host":"127.0.0.1","port":port,"username":"root","password":pw})
    r=await flow("bad"); assert r["errors"]=={"base":"invalid_auth"}
    st["out"]=out(a="Permission denied",b="Permission denied"); assert (await flow("pw"))["errors"]=={"base":"no_smart"}
    st["out"]=out(); r=await flow("pw"); assert r["type"]=="create_entry",r
    await hass.async_block_till_done()
    assert st["cmd"]==build_command()
    for x in sorted(hass.states.async_all(),key=lambda x:x.entity_id): print(x.entity_id,x.state,x.attributes["friendly_name"])
    e=hass.config_entries.async_entries(DOMAIN)[0]; c=e.runtime_data
    g=lambda i:hass.states.get(i).state
    ids={x.unique_id.removeprefix(e.entry_id+"_"):x.entity_id for x in er.async_entries_for_config_entry(er.async_get(hass),e.entry_id)}
    assert g(ids["sda_hours"])=="30894" and g(ids["sdb_temperature"])=="30" and g(ids["raid"])=="ok" and g(ids["raid_problem"])=="off"
    # Platte schlaeft + RAID degradiert
    st["out"]=out("[2/1] [U_]",b=SB); await c.async_refresh(); await hass.async_block_till_done()
    assert g(ids["raid"])=="degraded" and g(ids["raid_problem"])=="on" and g(ids["sdb_active"])=="off" and g(ids["sdb_hours"])=="21351"
    st["out"]=out(a=A.replace("PASSED","FAILED!")); await c.async_refresh(); await hass.async_block_till_done()
    assert g(ids["sda_smart_problem"])=="on"
    # abgeschnitten
    st["out"]=out()[:300]; await c.async_refresh(); await hass.async_block_till_done(); assert g(ids["raid"])=="unavailable"
    assert g(ids["last_poll"]) not in ("unavailable","unknown") and g(ids["last_poll"])==c.last_poll.isoformat()
    c.last_poll=c.last_poll.replace(year=2020); old=c.last_poll; await c.async_refresh(); assert c.last_poll==old
    # neuer Host-Key -> reauth, Passwort wird nicht gesendet
    s.close(); await s.wait_closed()
    st["out"]=out(); s=await server(st,asyncssh.generate_private_key("ssh-rsa"),port); st["cmd"]=None
    await c.async_refresh(); await hass.async_block_till_done(); assert st["cmd"] is None
    f=[f for f in hass.config_entries.flow.async_progress() if f["context"]["source"]=="reauth"]; assert f
    r=await hass.config_entries.flow.async_configure(f[0]["flow_id"],{"password":"pw"}); assert r["reason"]=="reauth_successful"
    await hass.async_block_till_done(); assert g(ids["raid"])=="ok"
    # Neu konfigurieren
    r=await hass.config_entries.flow.async_init(DOMAIN,context={"source":"reconfigure","entry_id":e.entry_id}); assert r["step_id"]=="reconfigure"
    assert "pw" not in str([getattr(k,"description",None) for k in r["data_schema"].schema])
    base={"host":"localhost","port":port,"username":"root"}
    r=await hass.config_entries.flow.async_configure(r["flow_id"],base|{"password":"bad"}); assert r["errors"]=={"base":"invalid_auth"} and e.data["host"]=="127.0.0.1"
    r=await hass.config_entries.flow.async_configure(r["flow_id"],base|{"password":"pw"}); assert r["reason"]=="reconfigure_successful"
    await hass.async_block_till_done(); assert e.data["host"]=="localhost" and g(ids["raid"])=="ok"
    # Intervall
    assert e.runtime_data.update_interval.total_seconds()==900
    r=await hass.config_entries.options.async_init(e.entry_id)
    with pytest.raises(Exception): await hass.config_entries.options.async_configure(r["flow_id"],{"scan_interval":1})
    r=await hass.config_entries.options.async_configure(r["flow_id"],{"scan_interval":60}); assert r["type"]=="create_entry"
    await hass.async_block_till_done(); assert e.runtime_data.update_interval.total_seconds()==3600 and g(ids["raid"])=="ok"
    assert await hass.config_entries.async_unload(e.entry_id); s.close(); await s.wait_closed()
def test_shell():
    assert subprocess.run(["sh","-n"],input=build_command(["sdb"]),text=True).returncode==0
    assert "@@end" in subprocess.run(["sh","-c",build_command()],text=True,capture_output=True).stdout

async def test_standby_at_setup(hass, hass_storage):
    """sdb schlaeft beim Einrichten: einmal wecken, danach letzte Werte, auch nach Neuladen."""
    st={"out":out(b=SB),"wake":out()}; key=asyncssh.generate_private_key("ssh-rsa")
    s=await server(st,key); port=s.sockets[0].getsockname()[1]
    e=MockConfigEntry(domain=DOMAIN,data={"host":"127.0.0.1","port":port,"username":"root","password":"pw","host_key":key.export_public_key().decode().strip()}); e.add_to_hass(hass)
    assert await hass.config_entries.async_setup(e.entry_id); await hass.async_block_till_done()
    n=lambda: st["cmds"].count(build_command(["sdb"]))
    t=lambda: hass.states.get("sensor.nas326_disk_sdb_temperature").state
    assert n()==1 and t()=="30"
    await e.runtime_data.async_refresh(); await hass.async_block_till_done()
    assert n()==1 and t()=="30" and hass.states.get("binary_sensor.nas326_disk_sdb_active").state=="off"
    await e.runtime_data._store.async_save(e.runtime_data._last)
    assert await hass.config_entries.async_reload(e.entry_id); await hass.async_block_till_done()
    assert n()==1 and t()=="30"
    assert await hass.config_entries.async_remove(e.entry_id); await hass.async_block_till_done()
    assert f"{DOMAIN}.{e.entry_id}" not in hass_storage
    s.close(); await s.wait_closed()

def test_wake_shell(tmp_path):
    """Nur die genannte Platte wird ohne -n standby gelesen."""
    f=tmp_path/"smartctl"; f.write_text("#!/bin/sh\necho ARGS $*\n"); f.chmod(0o755)
    c=build_command(["sdb"]).replace("PATH=",f"PATH={tmp_path}:",1).replace("$(grep -o 'sd[a-z]' /proc/mdstat | sort -u)","sda sdb")
    o=subprocess.run(["sh","-c",c],text=True,capture_output=True).stdout
    assert "ARGS -n standby -H -A /dev/sda" in o and "ARGS -H -A /dev/sdb" in o
