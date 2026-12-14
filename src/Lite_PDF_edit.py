# SPDX-License-Identifier: AGPL-3.0-only
"""Lite PDF Edit 2. Python 3.12, PyMuPDF 1.26.7, tkinterdnd2, Pillow."""
import os, sys, tempfile, math
from pathlib import Path
from io import BytesIO
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, colorchooser, font as tkfont
from tkinterdnd2 import TkinterDnD, DND_FILES
from PIL import Image, ImageTk
import pymupdf as pdf

pdf.TOOLS.set_small_glyph_heights(True)
FONTS = {"Arial":"arial","Times New Roman":"times","Calibri":"calibri",
         "Verdana":"verdana","Courier New":"cour","Segoe UI":"segoeui"}
BLUE="#155acb"
INK="#192f4e"
BG="#f8fafd"
R=pdf.Rect
P=pdf.Point

def fontfile(family,b,i):
    base=FONTS[family]
    suffix=("b" if b else "")+("i" if i else "")
    if base in ("arial","times","cour","segoeui") and suffix=="b": suffix="bd"
    if base=="segoeui" and suffix=="bi": base,suffix="segui","bi"
    path=Path(os.environ["WINDIR"])/"Fonts"/(base+suffix+".ttf")
    if not path.is_file(): raise ValueError("Выберите установленный шрифт.")
    return str(path)

def family_for(name,flags):
    return next((f for f in FONTS if f.lower().replace(" ","") in name.lower().replace(" ","")),
                "Courier New" if flags&8 or name.startswith("Cour") else
                "Times New Roman" if flags&4 or name.startswith("Ti") else "Arial")

def to_rgb(v):
    if len(v)==1: v=v*3
    if len(v)==4: v=[1-min(1,x+v[3]) for x in v[:3]]
    return sum(round(n*255)<<shift for n,shift in zip(v,(16,8,0)))

def fields(page):
    return [dict(kind="field",box=R(w.rect),xref=w.xref,text=(w.field_value or "").replace("\r\n","\n").replace("\r","\n"),
                 size=w.text_fontsize or 11,family=family_for(w.text_font or "",0),flags=0,
                 multi=bool(w.field_flags & 4096),limit=w.text_maxlen or 0,
                 color=to_rgb(w.text_color or [0,0,0]))
            for w in page.widgets(types=[pdf.PDF_WIDGET_TYPE_TEXT]) if not w.field_flags&8192]

def regions(page,paragraph=False):
    result=fields(page)
    widgets=[w.rect for w in page.widgets()]
    for block in page.get_text("dict",flags=pdf.TEXTFLAGS_DICT & ~pdf.TEXT_PRESERVE_IMAGES)["blocks"]:
        group=[]
        for line in block.get("lines",[]):
            if line["dir"][0]<.9999: continue
            for s in line["spans"]:
                r=R(s["bbox"])
                if not s["text"].strip() or any((r&w).get_area()>.4*r.get_area() for w in widgets): continue
                group.append(dict(kind="text",box=r,parts=[r],origin=P(s["origin"]),text=s["text"],
                                  family=family_for(s["font"],s["flags"]),flags=s["flags"],color=s["color"],
                                  size=s["size"],multi=False))
        result.extend(group)
    if not paragraph:return result
    grouped=[]
    for s in result:
        a=grouped[-1][-1] if grouped else None
        if (a and a["kind"]==s["kind"]=="text" and
            abs(a["box"].x0-s["box"].x0)<a["size"]*2 and
            .7*a["size"]<s["origin"].y-a["origin"].y<1.75*a["size"] and
            all(a[k]==s[k] for k in ("size","flags","family","color"))):
            grouped[-1].append(s)
        else:grouped.append([s])
    result=[]
    for group in grouped:
        if len(group)>1 and all(
            abs(a["box"].x0-b["box"].x0)<a["size"]*2 and
            .7*a["size"] < b["origin"].y-a["origin"].y < 1.9*a["size"] and
            all(a[k]==b[k] for k in ("size","flags","family","color")) for a,b in zip(group,group[1:])):
            item=group[0].copy()
            item.update(box=R(group[0]["box"]),multi=True,parts=[g["box"] for g in group],
                        text=" ".join(g["text"].strip() for g in group),
                        leading=(group[-1]["origin"].y-group[0]["origin"].y)/(len(group)-1))
            for part in item["parts"]: item["box"] |= part
            result.append(item)
        else: result.extend(group)
    return result

def normalized(text):
    return "".join(text.split())

def update_field(page,item,value,size,rgb):
    w=page.load_widget(item["xref"])
    if item["limit"] and len(value)>item["limit"]:
        raise ValueError(f"Поле допускает до {item['limit']} символов.")
    if not item["multi"] and "\n" in value: raise ValueError("Это однострочное поле.")
    if not item["multi"] and value:
        width=pdf.get_text_length(value,fontname="helv",fontsize=size)
        size=min(size,size*(w.rect.width-5)/max(.01,width))
    if size<2: raise ValueError("Текст не помещается в поле.")
    w.field_value=value
    w.text_fontsize=size
    w.text_color=list(pdf.sRGB_to_pdf(rgb))
    w.update()
    page=page.parent.reload_page(page)
    updated=page.load_widget(item["xref"])
    if normalized(updated.field_value or "")!=normalized(value):
        raise ValueError("PDF не принял новое значение поля.")
    if normalized(value) and normalized(value) not in normalized(page.get_textbox(item["box"]+(-2,-3,2,3))):
        raise ValueError("Поле не отображает весь текст. Уменьшите размер или сократите текст.")

def wrap_lines(text,font,size,width):
    lines=[]
    for line in text.split("\n"):
        while line and font.text_length(line,fontsize=size)>width+.2:
            lo,hi=0,len(line)
            while hi-lo>1:
                mid=(hi+lo)//2
                if font.text_length(line[:mid],fontsize=size)<=width: lo=mid
                else: hi=mid
            if not lo: raise ValueError("Слишком узкая область.")
            cut=line.rfind(" ",0,lo+1)
            if cut<=0: cut=lo
            lines.append(line[:cut])
            line=line[cut:].lstrip()
        lines.append(line)
    return lines

def change(data,index,item,value,style):
    family,bold,italic,size,rgb,fit=style
    if not 1<=size<=500: raise ValueError("Размер шрифта от 1 до 500 пт.")
    r=R(item["box"])
    with pdf.open(stream=data,filetype="pdf") as doc:
        page=doc[index]
        if item["kind"]=="field":
            update_field(page,item,value,size,rgb)
        else:
            scan=item["kind"]=="scan"
            if any(True for _ in page.annots(types=[pdf.PDF_ANNOT_REDACT])):
                raise ValueError("Сначала обработайте имеющиеся пометки удаления в PDF.")
            if any(w.rect.intersects(r) for w in page.widgets()):
                raise ValueError("Область пересекает поле формы. Щёлкните по самому полю в режиме «Текст».")
            path=fontfile(family,bold,italic)
            font=pdf.Font(fontfile=path)
            if any(not font.has_glyph(ord(c)) for c in value if c!="\n"):
                raise ValueError("Выберите шрифт, поддерживающий все символы.")
            if not item["multi"] and fit and value:
                size=min(size,size*r.width/max(.01,font.text_length(value,fontsize=size)))
            if size<1: raise ValueError("Текст слишком длинный.")
            lines=wrap_lines(value,font,size,r.width) if item["multi"] else [value]
            leading=item.get("leading",size*1.18)
            origin=P(item.get("origin",(r.x0,r.y0+size*.92)))
            if item["multi"] and value and origin.y+(len(lines)-1)*leading+size*.15>r.y1+1:
                raise ValueError("Текст не помещается по высоте. Уменьшите шрифт или сократите текст.")
            if any(origin.x+font.text_length(line,fontsize=size)>page.cropbox.width+.2 for line in lines):
                raise ValueError("Текст выходит за страницу.")
            if item["kind"]!="add":
                for part in item["parts"]:
                    area=R(part)
                    if not scan:
                        area.y0+=part.height*.34
                        area.y1-=part.height*.34
                        dx=min(.4,area.width*.2)
                        area.x0+=dx
                        area.x1-=dx
                    page.add_redact_annot(area,fill=(1,1,1) if scan else False,cross_out=False)
                page.apply_redactions(images=2 if scan else 0,graphics=0)
                for part in item["parts"]:
                    if normalized(page.get_textbox(part)):
                        raise ValueError("Не удалось полностью удалить старую строку. Изменение отменено.")
                if not scan and page.get_image_info():
                    for im in page.get_image_info():
                        if (R(im["bbox"])&r).get_area()>.9*r.get_area():
                            pix=page.get_pixmap(clip=r*page.rotation_matrix,colorspace=pdf.csGRAY)
                            if pix.width and pix.height and min(pix.samples)<150 and max(pix.samples)>210:
                                raise ValueError("Под текстом есть изображение. Используйте режим «Скан» для замены пикселей.")
            for j,line in enumerate(lines):
                if line:
                    page.insert_text((origin.x,origin.y+j*leading),line,fontsize=size,fontname="Lite"+Path(path).stem,
                                     fontfile=path,color=pdf.sRGB_to_pdf(rgb))
        out=doc.tobytes(garbage=1,deflate=True)
        with pdf.open(stream=out,filetype="pdf") as verify:
            if len(verify)!=len(doc): raise ValueError("Ошибка проверки страниц.")
            if item["kind"]=="field" and not any(normalized(w["text"])==normalized(value) and
                    abs(w["box"].x0-r.x0)<.1 and abs(w["box"].y0-r.y0)<.1 for w in fields(verify[index])):
                raise ValueError("Ошибка проверки сохранённого поля.")
        return out

def atomic(path,data):
    fd,name=tempfile.mkstemp(dir=path.parent,suffix=".tmp")
    try:
        with os.fdopen(fd,"wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(name,path)
    finally:
        Path(name).unlink(missing_ok=True)

def raster(page,dpi,kind):
    if page.rect.get_area()*(dpi/72)**2>70000000: raise ValueError("Выберите меньшее разрешение.")
    pix=page.get_pixmap(dpi=dpi,alpha=False,annots=True)
    out=BytesIO()
    Image.frombytes("RGB",(pix.width,pix.height),pix.samples).save(out,kind,quality=95,dpi=(dpi,dpi))
    return out.getvalue()

class Editor(TkinterDnD.Tk):
    def __init__(self):
        super().__init__()
        self.title("Lite PDF Edit 2")
        icon=Path(getattr(sys,"_MEIPASS",Path(__file__).resolve().parent.parent))/"assets"/"LitePDF.ico"
        if icon.exists(): self.iconbitmap(default=str(icon))
        self.geometry("1180x800")
        self.minsize(900,560)
        self.state("zoomed")
        self.option_add("*Font","{Segoe UI} 10")
        st=ttk.Style()
        st.theme_use("clam")
        st.configure(".",font=("Segoe UI",10),background=BG,foreground=INK)
        st.configure("TButton",padding=(9,5),background="#e6edf7",borderwidth=0)
        st.map("TButton",background=[("active","#d7e5fb")])
        st.configure("A.TButton",background=BLUE,foreground="white")
        st.map("A.TButton",background=[("active","#1648a4")])
        st.configure("Tool.TRadiobutton",padding=5)
        self.doc=self.edit=self.path=self.start=self.pan=self.saved=None
        self.undo_stack=[]
        self.redo_stack=[]
        self.z=1.25
        self.index=0
        self.mode=tk.StringVar(value="Текст")
        self.bold=tk.BooleanVar()
        self.italic=tk.BooleanVar()
        self.fit=tk.BooleanVar(value=True)
        self.msg=tk.StringVar(value="Перетащите PDF из Проводника прямо в окно.")
        self.footer=ttk.Label(self,textvariable=self.msg,padding=7)
        self.footer.pack(side="bottom",fill="x")
        def bar():
            row=ttk.Frame(self,padding=(9,5))
            row.pack(fill="x")
            return row
        def btn(row,title,fn,accent=False):
            w=ttk.Button(row,text=title,command=fn,style="A.TButton" if accent else "TButton",width=-1)
            w.pack(side="left",padx=2)
            return w
        def sep(row):
            ttk.Separator(row,orient="vertical").pack(side="left",fill="y",padx=7)
        a=bar()
        btn(a,"Открыть",self.open)
        btn(a,"Сохранить",self.save,True)
        btn(a,"Сохранить как…",lambda:self.save(True))
        btn(a,"PNG / JPG",self.export)
        sep(a)
        btn(a,"↶",self.undo)
        btn(a,"↷",self.redo)
        sep(a)
        btn(a,"‹",lambda:self.go(self.index-1))
        self.num=ttk.Entry(a,width=4,justify="center")
        self.num.pack(side="left")
        self.num.bind("<Return>",lambda e:self.go(int(self.num.get())-1) if self.num.get().isdigit() else None)
        self.total=ttk.Label(a,text="/ —")
        self.total.pack(side="left",padx=4)
        btn(a,"›",lambda:self.go(self.index+1))
        sep(a)
        btn(a,"−",lambda:self.zoom(self.z/1.15))
        self.percent=ttk.Label(a,width=6,text="125%",anchor="center")
        self.percent.pack(side="left")
        btn(a,"+",lambda:self.zoom(self.z*1.15))
        btn(a,"Ширина",lambda:self.fitpage(True))
        btn(a,"Страница",self.fitpage)
        b=bar()
        for label in ("Текст","Абзац","Добавить","Скан","Рука"):
            ttk.Radiobutton(b,text=label,value=label,variable=self.mode,command=self.tool,style="Tool.TRadiobutton").pack(side="left")
        sep(b)
        self.family=ttk.Combobox(b,values=list(FONTS),width=16,state="readonly")
        self.family.set("Arial")
        self.family.pack(side="left")
        self.family.bind("<<ComboboxSelected>>",lambda e:self.format_text())
        self.size=ttk.Spinbox(b,from_=1,to=500,width=5,command=self.format_text)
        self.size.pack(side="left",padx=4)
        self.size.set("12")
        self.size.bind("<Return>",lambda e:self.format_text())
        self.b=ttk.Checkbutton(b,text="Ж",variable=self.bold,command=self.format_text)
        self.i=ttk.Checkbutton(b,text="К",variable=self.italic,command=self.format_text)
        for w in (self.b,self.i): w.pack(side="left")
        self.color=tk.Button(b,bg="#000000",width=2,relief="flat",command=self.choose)
        self.color.pack(side="left",padx=6)
        ttk.Checkbutton(b,text="Подогнать",variable=self.fit,command=self.format_text).pack(side="left")
        btn(b,"Готово",self.commit,True)
        btn(b,"Отмена",self.cancel)
        frame=ttk.Frame(self)
        frame.pack(fill="both",expand=True)
        self.c=c=tk.Canvas(frame,bg="#dbe2eb",highlightthickness=0)
        y=ttk.Scrollbar(frame,command=c.yview)
        x=ttk.Scrollbar(frame,orient="horizontal",command=c.xview)
        y.pack(side="right",fill="y")
        x.pack(side="bottom",fill="x")
        c.pack(fill="both",expand=True)
        c.configure(yscrollcommand=y.set,xscrollcommand=x.set)
        c.bind("<Configure>",lambda e:self.layout())
        c.bind("<Button-1>",self.press)
        c.bind("<B1-Motion>",self.drag)
        c.bind("<ButtonRelease-1>",self.release)
        c.bind("<Button-2>",self.panstart)
        c.bind("<B2-Motion>",self.panning)
        c.bind("<ButtonRelease-2>",lambda e:setattr(self,"pan",None))
        c.bind("<Motion>",self.hover)
        c.bind("<Double-Button-1>",self.press)
        self.bind("<MouseWheel>",self.wheel)
        self.bind("<Escape>",lambda e:self.cancel())
        self.bind("<KeyPress>",self.key)
        self.protocol("WM_DELETE_WINDOW",self.close)
        self.drop_target_register(DND_FILES)
        self.dnd_bind("<<Drop>>",self.drop)
        if len(sys.argv)>1 and sys.argv[1].lower().endswith(".pdf"):
            self.after(150,lambda:self.open(sys.argv[1]))

    def drop(self,e):
        for name in self.tk.splitlist(e.data):
            if name.lower().endswith(".pdf"):
                self.open(name)
                return "copy"
        self.msg.set("Перетащите файл PDF.")
        return "refuse_drop"

    def key(self,e):
        ctrl=e.state&4
        if ctrl:
            fn={79:self.open,83:lambda:self.save(bool(e.state&1)),48:self.fitpage,187:lambda:self.zoom(self.z*1.15),189:lambda:self.zoom(self.z/1.15)}.get(e.keycode)
            if fn:
                fn()
                return "break"
        if isinstance(e.widget,(tk.Text,ttk.Entry,ttk.Combobox,ttk.Spinbox)): return
        if ctrl and e.keycode in (90,89):
            (self.undo if e.keycode==90 else self.redo)()
            return "break"
        if not self.doc: return
        if e.keysym in ("Next","Prior","Home","End"):
            self.go({"Next":self.index+1,"Prior":self.index-1,"Home":0,"End":len(self.doc)-1}[e.keysym])
        if e.keysym in ("Up","Down","Left","Right"):
            (self.c.yview_scroll if e.keysym in ("Up","Down") else self.c.xview_scroll)(1 if e.keysym in ("Down","Right") else -1,"units")

    def error(self,exc):
        messagebox.showerror("Lite PDF Edit",str(exc),parent=self)

    def confirm(self):
        if not self.commit(): return False
        if not self.doc or self.saved is self.data: return True
        answer=messagebox.askyesnocancel("Lite PDF Edit","Сохранить изменения перед закрытием?")
        return answer is False or (answer is True and self.save())

    def close(self):
        if self.confirm(): self.destroy()

    def open(self,name=None):
        if not self.confirm(): return
        name=name or filedialog.askopenfilename(filetypes=[("PDF","*.pdf")])
        if not name:return
        try:
            path=Path(name).resolve()
            data=path.read_bytes()
            doc=pdf.open(stream=data,filetype="pdf")
            if not doc.is_pdf or not len(doc) or doc.needs_pass: raise ValueError("Нужен PDF без пароля.")
            if not doc.permissions & (pdf.PDF_PERM_MODIFY|pdf.PDF_PERM_FORM):
                raise ValueError("Редактирование запрещено в этом PDF.")
            if doc.get_sigflags()>0 and not messagebox.askokcancel("Цифровые подписи","При редактировании цифровые подписи могут стать недействительными. Открыть для работы с копией?"):return
            self.path=self.source=path
            self.doc,self.data,self.saved=doc,data,data
            self.index=0
            self.undo_stack.clear()
            self.redo_stack.clear()
            self.mode.set("Текст")
            self.update_idletasks()
            self.z=min(1.55,max(.2,(self.c.winfo_width()-60)/doc[0].rect.width))
            self.render(True)
        except Exception as exc:self.error(exc)

    def caption(self):
        self.title(("* " if self.saved is not self.data else "")+self.path.name+"   •   Lite PDF Edit 2")

    def save(self,ask=False):
        if not self.doc or not self.commit():return False
        try:
            path=self.path
            if ask or path==self.source:
                name=filedialog.asksaveasfilename(initialdir=str(path.parent),initialfile=path.stem+"_edit.pdf",defaultextension=".pdf",filetypes=[("PDF","*.pdf")])
                if not name:return False
                path=Path(name).resolve()
            elif path.exists() and path.read_bytes()!=self.saved:
                if not messagebox.askyesno("Файл изменён","Файл на диске изменился. Сохранить под другим именем?"):return False
                return self.save(True)
            if path.suffix.lower()!=".pdf":raise ValueError("Нужно расширение .pdf")
            if path==self.source or (path.exists() and self.source.exists() and path.samefile(self.source)):
                raise ValueError("Сохраните первую копию под другим именем.")
            with pdf.open(stream=self.data,filetype="pdf") as check:
                if len(check)!=len(self.doc):raise ValueError("Ошибка проверки числа страниц.")
                check[self.index].get_pixmap(matrix=pdf.Matrix(.2,.2))
            atomic(path,self.data)
            self.saved=self.data
            self.path=path
            self.caption()
            self.msg.set("Сохранено   •   "+str(path))
            return True
        except Exception as exc:self.error(exc)
        return False

    def export(self):
        if not self.doc or not self.commit():return
        win=tk.Toplevel(self)
        win.title("Экспорт в изображение")
        win.transient(self)
        win.grab_set()
        win.geometry(f"+{self.winfo_rootx()+200}+{self.winfo_rooty()+130}")
        boxes=[]
        for label,choices in [("Страницы",["Текущая","Все страницы"]),("Формат",["PNG","JPEG"]),("Разрешение, DPI",[96,150,200,300,600])]:
            ttk.Label(win,text=label).pack(anchor="w",padx=20,pady=(10,3))
            box=ttk.Combobox(win,values=choices,state="readonly",width=28)
            box.current(1 if len(choices)>2 else 0)
            box.pack(padx=20)
            boxes.append(box)
        def run():
            allpages=boxes[0].current()
            kind=boxes[1].get()
            ext=".png" if kind=="PNG" else ".jpg"
            dpi=int(boxes[2].get())
            try:
                if allpages:
                    directory=filedialog.askdirectory(parent=win,initialdir=str(self.path.parent))
                    if not directory:return
                    jobs=[(i,Path(directory)/f"{self.path.stem}_{i+1:03d}{ext}") for i in range(len(self.doc))]
                    if any(p.exists() for _,p in jobs) and not messagebox.askyesno("Экспорт","Заменить одноимённые картинки?",parent=win):return
                else:
                    name=filedialog.asksaveasfilename(parent=win,initialdir=str(self.path.parent),initialfile=f"{self.path.stem}_{self.index+1:03d}{ext}",defaultextension=ext,filetypes=[(kind,"*"+ext)])
                    if not name:return
                    if Path(name).suffix.lower() not in ([ext,".jpeg"] if kind=="JPEG" else [ext]):raise ValueError("Проверьте расширение файла.")
                    jobs=[(self.index,Path(name))]
                win.destroy()
                for n,(index,path) in enumerate(jobs,1):
                    self.msg.set(f"Экспорт   {n} / {len(jobs)}")
                    self.update_idletasks()
                    atomic(path,raster(self.doc[index],dpi,kind))
                self.msg.set(f"Экспортировано изображений — {len(jobs)}   •   {jobs[0][1].parent}")
            except Exception as exc:self.error(exc)
        ttk.Button(win,text="Экспортировать",style="A.TButton",command=run).pack(padx=20,pady=15,fill="x")

    def render(self,reset=False):
        p=self.doc[self.index]
        self.items=regions(p,self.mode.get()=="Абзац")
        self.z=max(.05,min(8,self.z,math.sqrt(22000000/p.rect.get_area())))
        pix=p.get_pixmap(matrix=pdf.Matrix(self.z,self.z))
        self.photo=ImageTk.PhotoImage(Image.frombytes("RGB",(pix.width,pix.height),pix.samples))
        self.num.delete(0,"end")
        self.num.insert(0,str(self.index+1))
        self.total.configure(text=f"/ {len(self.doc)}")
        self.percent.configure(text=f"{self.z:.0%}")
        self.caption()
        self.layout()
        if reset:
            self.c.xview_moveto(0)
            self.c.yview_moveto(0)
        self.c.focus_set()
        self.hint()

    def hint(self):
        self.msg.set({"Текст":"Щёлкните в строке или поле формы, чтобы поставить курсор." if self.items else "Текст не найден. Выберите «Скан» и обведите строку.",
                      "Абзац":"Щёлкните по абзацу с одинаковым оформлением. Переносы ограничены его рамкой.",
                      "Скан":"Обведите строку. Пиксели внутри рамки будут заменены белым фоном.",
                      "Добавить":"Щёлкните по свободному месту или нарисуйте рамку для текста.",
                      "Рука":"Зажмите левую кнопку и перемещайте страницу."}[self.mode.get()]+"     •     Ctrl + колесо — масштаб     •     Средняя кнопка — перемещение")

    def layout(self):
        c=self.c
        c.delete("paper","hover","select")
        if not self.doc:
            x,y=c.winfo_width()/2,c.winfo_height()/2
            c.create_rectangle(x-235,y-90,x+235,y+90,fill="white",outline="#9cb2d2",dash=(6,4),tags="paper")
            c.create_text(x,y-17,text="Перетащите сюда PDF",font=("Segoe UI",18,"bold"),fill=INK,tags="paper")
            c.create_text(x,y+25,text="или нажмите, чтобы выбрать файл",font=("Segoe UI",11),fill=BLUE,tags="paper")
            return
        self.dx=max(20,(c.winfo_width()-self.photo.width())//2)
        self.dy=max(16,(c.winfo_height()-self.photo.height())//2)
        self.sw=self.photo.width()+2*self.dx
        self.sh=self.photo.height()+2*self.dy
        c.create_rectangle(self.dx+3,self.dy+3,self.dx+self.photo.width()+3,self.dy+self.photo.height()+3,fill="#b5bfce",outline="",tags="paper")
        c.create_image(self.dx,self.dy,anchor="nw",image=self.photo,tags="paper")
        c.tag_lower("paper")
        c.configure(scrollregion=(0,0,self.sw,self.sh))
        if self.edit and getattr(self,"window",None):self.place_edit()

    def go(self,index):
        if not self.doc or not self.commit():return
        self.index=max(0,min(len(self.doc)-1,index))
        self.render(True)

    def fitpage(self,width=False):
        if not self.doc:return
        r=self.doc[self.index].rect
        z=(self.c.winfo_width()-45)/r.width
        self.zoom(z if width else min(z,(self.c.winfo_height()-38)/r.height))
        self.c.yview_moveto(0)

    def zoom(self,z,x=None,y=None):
        if not self.doc:return
        c=self.c
        if x is None:x,y=c.winfo_width()/2,c.winfo_height()/2
        px,py=(c.canvasx(x)-self.dx)/self.z,(c.canvasy(y)-self.dy)/self.z
        self.z=max(.15,z)
        self.render()
        c.xview_moveto((self.dx+px*self.z-x)/self.sw)
        c.yview_moveto((self.dy+py*self.z-y)/self.sh)
        if self.edit:self.edit.focus_set()

    def wheel(self,e):
        if not self.doc:return
        if e.state&4:
            self.zoom(self.z*1.13**max(-3,min(3,e.delta/120)),e.x_root-self.c.winfo_rootx(),e.y_root-self.c.winfo_rooty())
        elif e.state&1:self.c.xview_scroll(-3 if e.delta>0 else 3,"units")
        elif e.widget is not self.edit:
            a,b=self.c.yview()
            if e.delta<0 and b>=.9999 and self.index+1<len(self.doc):self.go(self.index+1)
            elif e.delta>0 and a<=0 and self.index>0:
                old=self.index
                self.go(old-1)
                if self.index!=old:self.c.yview_moveto(1)
            else:self.c.yview_scroll(-2 if e.delta>0 else 2,"units")
        return "break"

    def panstart(self,e):
        self.pan=True
        self.c.scan_mark(e.x,e.y)

    def panning(self,e):
        if self.pan:self.c.scan_dragto(e.x,e.y,gain=1)

    def tool(self):
        if not self.doc:return
        if not self.commit():
            self.mode.set(self.oldmode)
            return
        self.items=regions(self.doc[self.index],self.mode.get()=="Абзац")
        self.c.focus_set()
        self.hint()

    def point(self,e):
        return P((self.c.canvasx(e.x)-self.dx)/self.z,(self.c.canvasy(e.y)-self.dy)/self.z)*self.doc[self.index].derotation_matrix

    def coords_for(self,r):
        a,b,d,f=r*self.doc[self.index].rotation_matrix
        return self.dx+a*self.z,self.dy+b*self.z,self.dx+d*self.z,self.dy+f*self.z

    def hit(self,pt):
        return min((s for s in self.items if pt in s["box"]),key=lambda s:(s["kind"]!="field",s["box"].get_area()),default=None)

    def hover(self,e):
        if not self.doc:return
        self.c.delete("hover")
        mode=self.mode.get()
        cur="hand2" if mode=="Рука" else "crosshair" if mode in ("Скан","Добавить") else "arrow"
        if mode in ("Текст","Абзац") and not self.edit:
            s=self.hit(self.point(e))
            if s:
                self.c.create_rectangle(*self.coords_for(s["box"]),outline=BLUE,tags="hover")
                cur="xterm"
        self.c.configure(cursor=cur)

    def press(self,e):
        if not self.doc:
            self.open()
            return
        if not self.commit():return
        self.c.focus_set()
        self.c.delete("hover")
        pt=self.point(e)
        mode=self.mode.get()
        if mode=="Рука":return self.panstart(e)
        if mode in ("Скан","Добавить"):
            self.start=pt
            return
        item=self.hit(pt)
        if item:self.begin(item,e)

    def drag(self,e):
        if self.pan:return self.panning(e)
        if self.edit and self.start is None:
            t=self.edit
            end=t.index(f"@{e.x_root-t.winfo_rootx()},{e.y_root-t.winfo_rooty()}")
            t.tag_remove("sel","1.0","end")
            first,last=("anchor_pos",end) if t.compare("anchor_pos","<",end) else (end,"anchor_pos")
            t.tag_add("sel",first,last)
            t.mark_set("insert",end)
            return
        if self.start is None:return
        self.c.delete("select")
        self.c.create_rectangle(*self.coords_for(R(self.start,self.point(e)).normalize()),outline=BLUE,width=2,tags="select")

    def release(self,e):
        self.pan=None
        if self.start is None:return
        r=R(self.start,self.point(e)).normalize()
        self.c.delete("select")
        self.start=None
        scan=self.mode.get()=="Скан"
        if not scan and (r.width<5 or r.height<5):r=R(r.x0,r.y0,r.x0+215,r.y0+35)
        p=self.doc[self.index]
        r &= p.rect*p.derotation_matrix
        if r.width<4 or r.height<4:return
        self.begin(dict(box=r,parts=[r],kind="scan" if scan else "add",text="",size=min(12,r.height*.78) if not scan else r.height*.78,
                        family="Arial",flags=0,color=0,multi=not scan),None)

    def begin(self,item,e):
        self.item=item
        self.oldmode=self.mode.get()
        field=item["kind"]=="field"
        if not self.doc.permissions & pdf.PDF_PERM_MODIFY and not (field and self.doc.permissions & pdf.PDF_PERM_FORM):
            self.msg.set("В документе разрешено только заполнение полей.")
            return
        self.family.set(item["family"])
        self.family.configure(state="disabled" if field else "readonly")
        for w in (self.b,self.i):w.configure(state="disabled" if field else "normal")
        self.size.set(str(round(item["size"],3)))
        self.bold.set(bool(item["flags"]&16))
        self.italic.set(bool(item["flags"]&2))
        self.color.configure(bg=f'#{item["color"]:06x}')
        self.original=self.style()
        self.window=None
        t=tk.Text(self.c,undo=True,wrap="word" if item["multi"] else "none",padx=0,pady=0,
                            relief="flat",bd=0,highlightthickness=1,highlightbackground=BLUE,highlightcolor=BLUE,
                            insertbackground=BLUE,selectbackground=BLUE,selectforeground="white",exportselection=False)
        t.insert("1.0",item["text"])
        t.edit_reset()
        self.window=self.c.create_window(0,0,window=t,anchor="nw",tags="editor")
        self.edit=t
        self.place_edit()
        t.focus_set()
        t.update_idletasks()
        if e:
            x,y,_,_=self.coords_for(item["box"])
            t.mark_set("insert",f"@{int(self.c.canvasx(e.x)-x)},{int(self.c.canvasy(e.y)-y)}")
        t.mark_set("anchor_pos","insert")
        t.bind("<KeyPress>",self.text_key)
        t.bind("<MouseWheel>",self.wheel)
        t.bind("<Button-3>",self.popup)
        self.msg.set(("Поле формы   •   " if field else "")+("Enter — новая строка    Ctrl + Enter — готово" if item["multi"] else "Enter — готово")+"    •    Esc — отмена    •    Ctrl + A — выделить всё")

    def text_key(self,e):
        t=self.edit
        if e.keysym=="Escape":
            self.cancel()
            return "break"
        if e.keysym in ("Return","KP_Enter"):
            if e.state&4 or not self.item["multi"]:
                self.commit()
                return "break"
        if e.keysym=="Tab":
            self.commit()
            return "break"
        if e.state&4:
            if e.keycode==65:
                t.tag_add("sel","1.0","end-1c")
                return "break"
            action={67:"Copy",86:"Paste",88:"Cut",90:"Undo",89:"Redo"}.get(e.keycode)
            if action:
                if action=="Paste" and t.tag_ranges("sel"):
                    try:t.clipboard_get()
                    except tk.TclError:return "break"
                    t.delete("sel.first","sel.last")
                t.event_generate("<<"+action+">>")
                return "break"
            if e.keycode in (66,73) and self.item["kind"]!="field":
                v=self.bold if e.keycode==66 else self.italic
                v.set(not v.get())
                self.format_text()
                return "break"
            if e.keycode in (79,83,48,187,189):return self.key(e)

    def popup(self,e):
        m=tk.Menu(self,tearoff=False)
        for title,cmd in [("Вырезать","Cut"),("Копировать","Copy"),("Вставить","Paste"),("Выделить всё","SelectAll")]:
            m.add_command(label=title,command=lambda a=cmd:self.edit.event_generate("<<"+a+">>"))
        m.tk_popup(e.x_root,e.y_root)

    def style(self):
        return self.family.get(),self.bold.get(),self.italic.get(),float(self.size.get().replace(",",".")),int(self.color["bg"][1:],16),self.fit.get()

    def place_edit(self):
        t=self.edit
        a,b,d,f=self.coords_for(self.item["box"])
        try:family,bold,italic,size,rgb,_=self.style()
        except ValueError:return
        if not 1<=size<=500:return
        self.tkfont=tkfont.Font(family=family,size=-max(4,round(size*self.z)),weight="bold" if bold else "normal",slant="italic" if italic else "roman")
        t.configure(font=self.tkfont,fg=f"#{rgb:06x}")
        self.c.coords(self.window,a-2,b-1)
        self.c.itemconfigure(self.window,width=max(14,d-a+5),height=max(f-b+4,self.tkfont.metrics("linespace")+5))

    def format_text(self):
        if self.edit:
            self.place_edit()
            self.edit.focus_set()

    def choose(self):
        c=colorchooser.askcolor(self.color["bg"])[1]
        if c:
            self.color.configure(bg=c)
            self.format_text()

    def cancel(self):
        if self.edit:
            self.c.delete("editor")
            self.edit.destroy()
            self.edit=None
            self.family.configure(state="readonly")
            for w in (self.b,self.i):w.configure(state="normal")
            self.c.focus_set()
            self.hint()
        self.c.delete("select","hover")
        self.start=None

    def commit(self):
        if not self.edit:return True
        try:
            value=self.edit.get("1.0","end-1c").replace("\r","").replace("\t","    ")
            if not self.item["multi"]:value=value.replace("\n"," ")
            style=self.style()
            if value==self.item["text"] and style==self.original and self.item["kind"]!="scan":
                self.cancel()
                return True
            new=change(self.data,self.index,self.item,value,style)
            self.cancel()
            self.undo_stack.append((self.data,self.index))
            while len(self.undo_stack)>1 and (len(self.undo_stack)>30 or sum(len(h[0]) for h in self.undo_stack)>220_000_000):
                self.undo_stack.pop(0)
            self.redo_stack.clear()
            self.restore(new,self.index)
            return True
        except Exception as exc:
            self.error(exc)
            if self.edit:self.edit.focus_set()
            return False

    def restore(self,data,index):
        doc=pdf.open(stream=data,filetype="pdf")
        self.data,self.doc,self.index=data,doc,index
        self.render()

    def history(self,src,dst):
        if self.edit:
            try:
                if src is self.undo_stack:self.edit.edit_undo()
                else:self.edit.edit_redo()
            except tk.TclError:pass
            return
        if src:
            dst.append((self.data,self.index))
            self.restore(*src.pop())

    def undo(self):self.history(self.undo_stack,self.redo_stack)
    def redo(self):self.history(self.redo_stack,self.undo_stack)

if __name__=="__main__":
    Editor().mainloop()
