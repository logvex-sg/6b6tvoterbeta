#!/usr/bin/env python3
"""Local vote tracker. No automatic submissions or network requests."""
import argparse
import json
import math
import os
import re
import time
import tkinter as tk
import webbrowser
from datetime import datetime
from pathlib import Path
from tkinter import ttk, messagebox, simpledialog

SITES = {
    'MCLike': 'https://mclike.com/vote-192064',
    'Minecraft Buzz': 'https://minecraft.buzz/vote/3975',
    'Minecraft MP': 'https://minecraft-mp.com/server/299178/vote/',
    'Minecraft-Server-List.com': 'https://minecraft-server-list.com/server/508388/vote/',
    'minecraft-serverlist.com': 'https://minecraft-serverlist.com/server/6982/vote',
    'MinecraftServers.org': 'https://minecraftservers.org/vote/630986',
    'CurseForge': 'https://www.curseforge.com/servers/minecraft/game/6b6t-1/vote',
}
CONFIG_HOME = Path(os.environ.get('APPDATA', Path.home() / 'AppData' / 'Roaming')) if os.name == 'nt' else Path(os.environ.get('XDG_CONFIG_HOME', Path.home() / '.config'))
CONFIG = CONFIG_HOME / '6b6t-voter' / 'dashboard-v2.json'
OLD = CONFIG.with_name('state.json')
USERNAME = re.compile(r'[A-Za-z0-9_]{3,16}')
STATES = ('Pending', 'Opened', 'CAPTCHA', 'Confirmed', 'Error', 'Timeout')
COLORS = {'Pending':'#a7b3c4','Opened':'#93c5fd','CAPTCHA':'#fbbf24','Confirmed':'#86efac','Error':'#fca5a5','Timeout':'#fdba74'}


def number(value, default=0):
    try:
        v = float(value)
        return v if math.isfinite(v) and v >= 0 else default
    except (ValueError, TypeError, OverflowError):
        return default


def read_json(path):
    try:
        data = json.loads(path.read_text())
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def load(path=CONFIG, legacy=OLD):
    raw = read_json(path if path.exists() else legacy)
    profiles = raw.get('profiles', {})
    if not isinstance(profiles, dict): profiles = {}
    records = raw.get('records', {})
    if not isinstance(records, dict): records = {}
    users = raw.get('users', [])
    if not isinstance(users, list): users = []
    result = {'profiles': {}, 'records': {}, 'events': []}
    seen = set()
    for u in list(profiles) + users:
        if not isinstance(u, str) or not USERNAME.fullmatch(u) or u.casefold() in seen: continue
        seen.add(u.casefold())
        prof = profiles.get(u, {})
        if not isinstance(prof, dict): prof = {}
        enabled = prof.get('sites', list(SITES))
        if not isinstance(enabled, list): enabled = list(SITES)
        result['profiles'][u] = {'sites':[s for s in SITES if s in enabled], 'minutes':max(1,min(1440,number(prof.get('minutes'),5))), 'reminder_at':number(prof.get('reminder_at')), 'label':str(prof.get('label',''))[:100]}
        rows = records.get(u, {})
        if not isinstance(rows, dict): rows = {}
        result['records'][u] = {}
        for site in SITES:
            r = rows.get(site, {})
            if not isinstance(r, dict): continue
            status = r.get('status','Pending')
            if status == 'Needs help': status = 'CAPTCHA'
            if status not in STATES: status = 'Pending'
            result['records'][u][site] = {'status':status,'confirmed_at':number(r.get('confirmed_at')), 'check_at':number(r.get('check_at')), 'cooldown_hours':min(8760,number(r.get('cooldown_hours'),24)), 'cooldown_until':number(r.get('cooldown_until')), 'note':str(r.get('note',''))[:1000]}
    events = raw.get('events', [])
    if isinstance(events, list): result['events'] = [str(x)[:1500] for x in events[-500:]]
    return result


def store(data, path=CONFIG):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(data, indent=2), encoding='utf-8')
    temp.replace(path)


def countdown(ts, now=None):
    if not ts: return 'Not set'
    left = math.ceil(ts - (time.time() if now is None else now))
    if left <= 0: return 'Check site'
    h, rem = divmod(left,3600)
    m,s = divmod(rem,60)
    return f'{h:02d}:{m:02d}:{s:02d}'


def cooldown_text(ts, now=None):
    return 'Ready' if not ts or ts <= (time.time() if now is None else now) else countdown(ts, now)


def stamp(ts):
    return datetime.fromtimestamp(ts).strftime('%d %b %H:%M') if ts else '—'


class Dashboard(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title('6b6t | Vote dashboard')
        self.geometry('1250x760'); self.minsize(1000,620)
        self.configure(bg='#101722')
        self.data = load(); self.profiles = self.data['profiles']; self.records = self.data['records']
        self.rows = {}; self.account_rows = {}; self.current = None
        self.username = tk.StringVar(); self.filter = tk.StringVar(value='All'); self.search = tk.StringVar()
        self.feedback = tk.StringVar(value='Select a site to open it and submit manually.')
        self.metrics = [tk.StringVar() for _ in range(4)]
        self.style_ui(); self.build(); self.refresh(); self.tick()
        self.protocol('WM_DELETE_WINDOW',self.close)

    def style_ui(self):
        s=ttk.Style(self); s.theme_use('clam')
        s.configure('.',background='#101722',foreground='#e5edf7',fieldbackground='#1b2839',font=('Sans',10))
        s.configure('TButton',background='#26374d',padding=(9,7),borderwidth=0)
        s.map('TButton',background=[('active','#39536e')])
        s.configure('TEntry',padding=6,insertcolor='white')
        s.configure('TCombobox',padding=4)
        s.configure('Treeview',background='#182434',fieldbackground='#182434',rowheight=31,borderwidth=0)
        s.configure('Treeview.Heading',background='#26374d',padding=7)
        s.map('Treeview',background=[('selected','#36577c')],foreground=[('selected','white')])
        s.configure('Title.TLabel',font=('Sans',23,'bold'))
        s.configure('Metric.TLabel',font=('Sans',20,'bold'),foreground='#a5d5ff')
        s.configure('Muted.TLabel',foreground='#9aacc2')
        s.configure('TLabelframe',padding=8); s.configure('TLabelframe.Label',foreground='#a5d5ff')

    def build(self):
        root=ttk.Frame(self,padding=16); root.pack(fill='both',expand=True)
        ttk.Label(root,text='6b6t  /  Vote dashboard',style='Title.TLabel').pack(anchor='w')
        ttk.Label(root,text='Account profiles  ·  site cooldowns  ·  manual voting',style='Muted.TLabel').pack(anchor='w',pady=(0,12))
        cards=ttk.Frame(root); cards.pack(fill='x',pady=(0,12))
        for i,label in enumerate(('Accounts','Confirmed sites','CAPTCHA assistance','Errors / timeouts')):
            cards.columnconfigure(i,weight=1)
            c=ttk.LabelFrame(cards,text=label); c.grid(row=0,column=i,sticky='ew',padx=(0,6))
            ttk.Label(c,textvariable=self.metrics[i],style='Metric.TLabel').pack(anchor='w')
        pan=ttk.Panedwindow(root,orient='horizontal'); pan.pack(fill='both',expand=True)
        left=ttk.Frame(pan,padding=(0,0,8,0)); right=ttk.Frame(pan); pan.add(left,weight=1); pan.add(right,weight=4)
        ttk.Label(left,text='ACCOUNTS').pack(anchor='w')
        a=ttk.Frame(left); a.pack(fill='x',pady=6)
        ttk.Entry(a,textvariable=self.username,width=14).pack(side='left',fill='x',expand=True)
        ttk.Button(a,text='Add',command=self.add).pack(side='left',padx=(4,0))
        self.accounts=ttk.Treeview(left,columns=('name','next'),show='headings',selectmode='browse',height=10)
        self.accounts.heading('name',text='Profile'); self.accounts.heading('next',text='Reminder')
        self.accounts.column('name',width=125); self.accounts.column('next',width=100)
        self.accounts.pack(fill='both',expand=True); self.accounts.bind('<<TreeviewSelect>>',self.select_account)
        for title,fn in [('All accounts',self.show_all),('Open ready sites',self.open_ready),('Profile settings',self.settings),('Start / restart reminder',self.remind),('Cancel reminder',self.cancel_reminder),('Remove account',self.remove)]:
            ttk.Button(left,text=title,command=fn).pack(fill='x',pady=(5,0))
        bar=ttk.Frame(right); bar.pack(fill='x',pady=(0,8))
        ttk.Label(bar,text='VOTING SITES').pack(side='left')
        f=ttk.Combobox(bar,textvariable=self.filter,values=('All','CAPTCHA','Errors / timeouts','Confirmed','Pending / opened'),state='readonly',width=18); f.pack(side='right')
        f.bind('<<ComboboxSelected>>',lambda e:self.refresh_rows())
        ent=ttk.Entry(bar,textvariable=self.search,width=17); ent.pack(side='right',padx=6); ent.bind('<KeyRelease>',lambda e:self.refresh_rows())
        ttk.Label(bar,text='Search').pack(side='right')
        table=ttk.Frame(right); table.pack(fill='both',expand=True)
        self.tree=ttk.Treeview(table,columns=('user','site','status','last','cooldown','next','note'),show='headings',selectmode='browse')
        for k,t,w in [('user','Account',105),('site','Website',180),('status','Status',100),('last','Confirmed',105),('cooldown','Cooldown',105),('next','Check reminder',105),('note','Detail',145)]:
            self.tree.heading(k,text=t); self.tree.column(k,width=w,minwidth=60)
        self.tree.pack(side='left',fill='both',expand=True)
        scroll=ttk.Scrollbar(table,orient='vertical',command=self.tree.yview); scroll.pack(side='right',fill='y'); self.tree.configure(yscrollcommand=scroll.set)
        for st,c in COLORS.items(): self.tree.tag_configure(st,foreground=c)
        self.tree.bind('<Double-1>',lambda e:self.open_site())
        buttons=ttk.Frame(right); buttons.pack(fill='x',pady=8)
        for text,fn in [('Open + copy name',self.open_site),('Confirm vote',self.confirm),('CAPTCHA',lambda:self.mark('CAPTCHA')),('Error',lambda:self.mark('Error')),('Timeout',lambda:self.mark('Timeout')),('Reset',lambda:self.mark('Pending'))]:
            ttk.Button(buttons,text=text,command=fn).pack(side='left',padx=(0,3))
        b=ttk.Frame(right); b.pack(fill='x')
        ttk.Button(b,text='Set site cooldown',command=self.site_cooldown).pack(side='left')
        ttk.Button(b,text='Set site check reminder',command=self.site_reminder).pack(side='left')
        ttk.Button(b,text='Show CAPTCHA queue',command=lambda:self.set_filter('CAPTCHA')).pack(side='left',padx=5)
        ttk.Button(b,text='Activity log',command=self.log_window).pack(side='left')
        ttk.Label(root,textvariable=self.feedback,style='Muted.TLabel',wraplength=1050).pack(anchor='w',pady=(12,3))
        ttk.Label(root,text='Cooldowns start after manual confirmation. Site rules determine eligibility; CAPTCHA and votes remain manual.',style='Muted.TLabel').pack(anchor='w')

    def save(self):
        try: store(self.data)
        except OSError as e: self.feedback.set(f'Save failed: {e}')

    def event(self,text):
        self.data['events'].append(f'{stamp(time.time())}  {text}'); self.data['events']=self.data['events'][-500:]; self.feedback.set(text); self.save()

    def record(self,u,s): return self.records.setdefault(u,{}).setdefault(s,{'status':'Pending','confirmed_at':0,'check_at':0,'cooldown_hours':24,'cooldown_until':0,'note':''})

    def add(self):
        u=self.username.get().strip()
        if not USERNAME.fullmatch(u): messagebox.showerror('Invalid name','Use 3–16 letters, numbers or underscores.'); return
        if any(x.casefold()==u.casefold() for x in self.profiles): self.feedback.set('Account already exists.'); return
        self.profiles[u]={'sites':list(SITES),'minutes':5,'reminder_at':0,'label':''}; self.username.set(''); self.current=u; self.event(f'Added {u}'); self.refresh()

    def selected(self):
        sel=self.tree.selection(); return self.rows.get(sel[0]) if sel else None

    def selected_account(self):
        sel=self.accounts.selection(); return self.account_rows.get(sel[0]) if sel else self.current

    def select_account(self,event=None):
        sel=self.accounts.selection()
        if sel and self.account_rows.get(sel[0]) != self.current:
            self.current=self.account_rows.get(sel[0]); self.refresh_rows()

    def show_all(self):
        self.current=None; self.accounts.selection_remove(*self.accounts.selection()); self.refresh_rows()

    def set_filter(self,v):
        self.show_all(); self.filter.set(v); self.refresh_rows()

    def refresh(self):
        self.accounts.delete(*self.accounts.get_children()); self.account_rows.clear()
        for u,p in self.profiles.items():
            iid=self.accounts.insert('','end',values=(u,countdown(p['reminder_at']))); self.account_rows[iid]=u
            if u==self.current: self.accounts.selection_set(iid)
        self.refresh_rows()

    def refresh_rows(self):
        previous=self.selected(); self.tree.delete(*self.tree.get_children()); self.rows.clear(); f=self.filter.get(); q=self.search.get().casefold()
        counts={st:0 for st in STATES}
        for u,p in self.profiles.items():
            for site in p['sites']:
                r=self.record(u,site); st=r['status']; counts[st]+=1
                if self.current and u!=self.current: continue
                if q and q not in f'{u} {site} {r["note"]}'.casefold(): continue
                if f=='Errors / timeouts' and st not in ('Error','Timeout'): continue
                if f=='Pending / opened' and st not in ('Pending','Opened'): continue
                if f in ('CAPTCHA','Confirmed') and st!=f: continue
                iid=self.tree.insert('','end',values=(u,site,st,stamp(r['confirmed_at']),cooldown_text(r['cooldown_until']),countdown(r['check_at']),r['note']),tags=(st,)); self.rows[iid]=(u,site)
                if previous==(u,site): self.tree.selection_set(iid)
        for v,n in zip(self.metrics,(len(self.profiles),counts['Confirmed'],counts['CAPTCHA'],counts['Error']+counts['Timeout'])): v.set(str(n))

    def settings(self):
        u=self.selected_account()
        if not u: self.feedback.set('Select an account first.'); return
        p=self.profiles[u]; w=tk.Toplevel(self); w.title(f'Profile settings — {u}'); w.transient(self); w.grab_set(); w.configure(bg='#101722')
        frame=ttk.Frame(w,padding=18); frame.pack(fill='both',expand=True)
        mins=tk.StringVar(value=str(p['minutes'])); label=tk.StringVar(value=p['label'])
        ttk.Label(frame,text='Local reminder interval (minutes)').pack(anchor='w'); ttk.Entry(frame,textvariable=mins).pack(fill='x')
        ttk.Label(frame,text='Profile note').pack(anchor='w',pady=(10,0)); ttk.Entry(frame,textvariable=label).pack(fill='x')
        ttk.Label(frame,text='Enabled websites').pack(anchor='w',pady=(12,3)); checks={}
        for s in SITES:
            checks[s]=tk.BooleanVar(value=s in p['sites']); ttk.Checkbutton(frame,text=s,variable=checks[s]).pack(anchor='w')
        def apply():
            n=number(mins.get())
            if not 1<=n<=1440: messagebox.showerror('Invalid interval','Choose 1–1440 minutes.',parent=w); return
            p.update(minutes=n,label=label.get()[:100],sites=[s for s in SITES if checks[s].get()]); self.event(f'Updated profile {u}'); self.refresh(); w.destroy()
        ttk.Button(frame,text='Save settings',command=apply).pack(fill='x',pady=(12,0))

    def remind(self):
        u=self.selected_account()
        if not u: self.feedback.set('Select an account first.'); return
        p=self.profiles[u]; p['reminder_at']=time.time()+p['minutes']*60; self.event(f'Local check reminder set for {u}'); self.refresh()

    def cancel_reminder(self):
        u=self.selected_account()
        if u: self.profiles[u]['reminder_at']=0; self.event(f'Cancelled reminder for {u}'); self.refresh()

    def remove(self):
        u=self.selected_account()
        if u and messagebox.askyesno('Remove account',f'Remove {u} and its local records?'):
            self.profiles.pop(u); self.records.pop(u,None); self.current=None; self.event(f'Removed {u}'); self.refresh()

    def open_ready(self):
        u=self.selected_account()
        if not u: self.feedback.set('Select an account first.'); return
        ready=[s for s in self.profiles[u]['sites'] if self.record(u,s)['cooldown_until'] <= time.time()]
        if not ready: self.feedback.set(f'{u}: all enabled sites are in cooldown.'); return
        for s in ready: self.open_site((u,s))

    def open_site(self,pair=None):
        pair=pair or self.selected()
        if not pair: self.feedback.set('Select a website row first.'); return
        u,s=pair; r=self.record(u,s)
        if r['cooldown_until'] > time.time():
            self.feedback.set(f'{u} / {s}: cooldown remaining {cooldown_text(r["cooldown_until"])}. Check the site rules before voting again.'); return
        self.clipboard_clear(); self.clipboard_append(u)
        try:
            if not webbrowser.open(SITES[s],new=2): raise RuntimeError('Default browser did not open')
        except Exception as e:
            r.update(status='Error',note=str(e)); self.event(f'{u} / {s}: {e}'); self.refresh_rows(); return
        r.update(status='Opened',note='')
        self.event(f'Opened {s} for {u}; name copied. Complete the vote manually.'); self.refresh_rows()

    def mark(self,status):
        pair=self.selected()
        if not pair: self.feedback.set('Select a website row first.'); return
        u,s=pair; r=self.record(u,s); note=''
        if status in ('Error','Timeout','CAPTCHA'):
            note=simpledialog.askstring(status,'Optional detail:',parent=self)
            if note is None: return
        r.update(status=status,note=note[:1000]); self.event(f'{u} / {s}: {status} {note}'); self.refresh_rows()

    def confirm(self):
        pair=self.selected()
        if not pair: self.feedback.set('Select a website row first.'); return
        u,s=pair
        if not messagebox.askyesno('Confirm vote',f'Did {s} explicitly accept your vote for {u}?'): return
        r=self.record(u,s); now=time.time(); r.update(status='Confirmed',confirmed_at=now,cooldown_until=now+r['cooldown_hours']*3600,note='Manually confirmed',check_at=0)
        self.event(f'{u} / {s}: vote manually confirmed'); self.refresh_rows()

    def site_cooldown(self):
        pair=self.selected()
        if not pair: self.feedback.set('Select a website row first.'); return
        u,s=pair; r=self.record(u,s)
        hours=simpledialog.askfloat('Site cooldown','Hours after a confirmed vote (0 disables the local cooldown; follow the site rules):',parent=self,minvalue=0,maxvalue=8760,initialvalue=r['cooldown_hours'])
        if hours is None: return
        r['cooldown_hours']=hours
        r['cooldown_until']=r['confirmed_at']+hours*3600 if r['confirmed_at'] else 0
        self.event(f'Local cooldown set to {hours:g} hours for {u} / {s}'); self.refresh_rows()

    def site_reminder(self):
        pair=self.selected()
        if not pair: self.feedback.set('Select a website row first.'); return
        u,s=pair
        n=simpledialog.askfloat('Site check reminder','Minutes until you want to check this site again (not a vote cooldown):',parent=self,minvalue=1,maxvalue=525600,initialvalue=1440)
        if n is None: return
        self.record(u,s)['check_at']=time.time()+n*60; self.event(f'Check reminder set for {u} / {s}'); self.refresh_rows()

    def log_window(self):
        w=tk.Toplevel(self); w.title('Activity log'); w.geometry('850x440')
        t=tk.Text(w,bg='#182434',fg='#e5edf7',wrap='word',padx=10,pady=10); t.pack(fill='both',expand=True); t.insert('1.0','\n'.join(reversed(self.data['events']))); t.configure(state='disabled')

    def tick(self):
        now=time.time(); due=[]
        for iid,u in self.account_rows.items():
            p=self.profiles[u]; ts=p['reminder_at']
            if ts and ts<=now: p['reminder_at']=now+p['minutes']*60; due.append(u); self.accounts.set(iid,'next',countdown(p['reminder_at'],now))
            else: self.accounts.set(iid,'next',countdown(ts,now))
        for iid,(u,s) in self.rows.items():
            r=self.record(u,s); self.tree.set(iid,'next',countdown(r['check_at'],now)); self.tree.set(iid,'cooldown',cooldown_text(r['cooldown_until'],now))
        if due: self.bell(); self.event('Local check reminder due: '+', '.join(due)+'. No votes submitted.')
        self.after(1000,self.tick)

    def close(self): self.save(); self.destroy()


def self_test():
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        p=Path(d)/'state.json'; old=Path(d)/'old.json'
        old.write_text(json.dumps({'users':['TestUser','testuser','bad!'],'records':{'TestUser':{'MCLike':{'status':'Needs help'}}}}))
        data=load(p,old); assert list(data['profiles'])==['TestUser']; assert data['records']['TestUser']['MCLike']['status']=='CAPTCHA'
        store(data,p); assert load(p,old)==data
        assert countdown(301,1)=='00:05:00'; assert countdown(1,2)=='Check site'; assert number(float('nan'))==0
        assert cooldown_text(301,1)=='00:05:00'; assert cooldown_text(1,2)=='Ready'
        assert data['records']['TestUser']['MCLike']['cooldown_hours']==24
    print('PASS: migration, duplicate validation, persistence and cooldowns')

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__); parser.add_argument('--self-test',action='store_true'); args=parser.parse_args()
    if args.self_test: self_test()
    else: Dashboard().mainloop()
