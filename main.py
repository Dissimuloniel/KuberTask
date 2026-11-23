import os
from contextlib import asynccontextmanager
from datetime import date, datetime
from typing import Optional
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import (
  CheckConstraint,
  Date,
  DateTime,
  ForeignKey,
  Integer,
  String,
  create_engine,
  select,)
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

load_dotenv()
DATABASE_URL = os.getenv(
    "DATABASE_URL",
  "postgresql+psycopg://postgres:library123@localhost:5432/library_db",
)
engine = create_engine(DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

class Base(DeclarativeBase):
    pass

class Book(Base):
    __tablename__ = "books"
    __table_args__ = (
        CheckConstraint("year IS NULL OR year >= 0", name="ck_books_year_nonnegative"),
        CheckConstraint("copies_total >= 0", name="ck_books_total_nonnegative"),
        CheckConstraint("copies_available >= 0", name="ck_books_available_nonnegative"),
        CheckConstraint(
            "copies_available <= copies_total", name="ck_books_available_lte_total"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    title: Mapped[str] = mapped_column(String(250), nullable=False, index=True)
    author: Mapped[str] = mapped_column(String(200), nullable=False)
    year: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    isbn: Mapped[Optional[str]] = mapped_column(String(20), unique=True, nullable=True)
    copies_total: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    copies_available: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

class Loan(Base):
    __tablename__ = "loans"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    book_id: Mapped[int] = mapped_column(ForeignKey("books.id"), nullable=False, index=True)
    reader_name: Mapped[str] = mapped_column(String(200), nullable=False)
    loan_date: Mapped[date] = mapped_column(Date, nullable=False, default=date.today)
    returned_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

class BookCreate(BaseModel):
    title: str = Field(min_length=1, max_length=250)
    author: str = Field(min_length=1, max_length=200)
    year: Optional[int] = Field(default=None, ge=0, le=2100)
    isbn: Optional[str] = Field(default=None, max_length=20)
    copies_total: int = Field(default=1, ge=0, le=100000)

class BookUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=250)
    author: Optional[str] = Field(default=None, min_length=1, max_length=200)
    year: Optional[int] = Field(default=None, ge=0, le=2100)
    isbn: Optional[str] = Field(default=None, max_length=20)
    copies_total: Optional[int] = Field(default=None, ge=0, le=100000)

class BookOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    title: str
    author: str
    year: Optional[int]
    isbn: Optional[str]
    copies_total: int
    copies_available: int

class LoanCreate(BaseModel):
    book_id: int = Field(gt=0)
    reader_name: str = Field(min_length=1, max_length=200)

class LoanOut(BaseModel):
    id: int
    book_id: int
    reader_name: str
    loan_date: date
    returned_at: Optional[datetime]
    book_title: str

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield
app = FastAPI(
    title="Система учёта книг библиотеки",
    description="Управление каталогом книг и их выдачей читателям.",
    version="1.0.0",
    lifespan=lifespan,)
@app.get("/", response_class=HTMLResponse, include_in_schema=False)

def home():
    return HTMLResponse(r"""
<!DOCTYPE html>
<html lang="ru">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Библиотека — система учёта книг</title>
  <style>
    :root { color-scheme: light; --bg:#f4f6fb; --card:#fff; --ink:#20283a; --muted:#687386; --primary:#3157c8; --border:#e2e7f0; --green:#177245; --red:#b42318; }
    * { box-sizing:border-box; }
    body { margin:0; font-family: Inter, "Segoe UI", Arial, sans-serif; background:var(--bg); color:var(--ink); }
    header { background:linear-gradient(125deg,#203a8f,#4268d5); color:white; padding:30px 20px; }
    .header-inner, main { max-width:1120px; margin:0 auto; }
    h1 { margin:0 0 8px; font-size:clamp(25px,4vw,36px); }
    header p { margin:0; color:#e4eaff; }
    main { padding:24px 18px 50px; }
    .stats { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:14px; margin-bottom:20px; }
    .stat, .panel { background:var(--card); border:1px solid var(--border); border-radius:16px; box-shadow:0 4px 14px #17255408; }
    .stat { padding:18px 20px; }
    .stat .number { font-size:28px; font-weight:750; margin-top:5px; }
    .muted { color:var(--muted); font-size:14px; }
    .layout { display:grid; grid-template-columns:minmax(260px, .8fr) minmax(0, 1.6fr); gap:18px; align-items:start; }
    .panel { padding:20px; margin-bottom:18px; min-width:0; }
    h2 { font-size:19px; margin:0 0 16px; }
    label { display:block; font-size:13px; font-weight:650; margin:12px 0 6px; }
    input, select { width:100%; padding:10px 11px; border:1px solid #cbd3e1; border-radius:9px; font:inherit; background:#fff; color:var(--ink); }
    input:focus, select:focus { outline:2px solid #b8c7ff; border-color:var(--primary); }
    button { border:0; border-radius:9px; padding:10px 13px; background:var(--primary); color:white; font-weight:650; cursor:pointer; font:inherit; }
    button:hover { filter:brightness(.94); }
    button.secondary { background:#e9edfa; color:#263d8d; }
    button.danger { background:#fff0ef; color:var(--red); }
    button.small { padding:7px 9px; font-size:13px; }
    .submit { width:100%; margin-top:16px; }
    .toolbar { display:flex; justify-content:space-between; align-items:center; gap:10px; flex-wrap:wrap; margin-bottom:12px; }
    .toolbar h2 { margin:0; }
    .table-wrap { overflow-x:auto; }
    table { border-collapse:collapse; width:100%; font-size:14px; }
    th, td { padding:12px 10px; border-bottom:1px solid var(--border); text-align:left; vertical-align:middle; }
    th { color:var(--muted); font-size:12px; text-transform:uppercase; letter-spacing:.04em; white-space:nowrap; }
    td:first-child { font-weight:650; }
    .availability { white-space:nowrap; }
    .status { padding:5px 8px; border-radius:999px; font-size:12px; background:#e5f6ed; color:var(--green); white-space:nowrap; }
    .status.out { background:#fff0db; color:#965400; }
    .empty { padding:22px 8px; text-align:center; color:var(--muted); }
    .message { display:none; padding:11px 13px; margin:0 0 16px; border-radius:10px; font-size:14px; }
    .message.ok { display:block; color:#17603d; background:#e7f7ed; }
    .message.error { display:block; color:#9f2118; background:#fff0ef; }
    .loan-row { display:flex; justify-content:space-between; align-items:center; gap:12px; padding:12px 0; border-bottom:1px solid var(--border); }
    .loan-row:last-child { border-bottom:0; }
    .loan-title { font-weight:650; margin-bottom:4px; }
    .loan-meta { color:var(--muted); font-size:13px; }
    .api-link { color:#fff; text-decoration:underline; }
    footer { color:var(--muted); font-size:13px; text-align:center; margin-top:20px; }
    @media (max-width:800px) { .layout { grid-template-columns:1fr; } .stats { grid-template-columns:1fr; gap:9px; } .stat { padding:13px 16px; } .stat .number { font-size:23px; } }
  </style>
</head>
<body>
<header>
  <div class="header-inner">
    <h1>Библиотека</h1>
    <p style="margin-top:10px;font-size:13px">Для технической документации: <a class="api-link" href="/docs">API</a></p>
  </div>
</header>
<main>
  <div id="message" class="message" role="status"></div>
  <section class="stats">
    <div class="stat"><div class="muted">Книг в каталоге</div><div class="number" id="book-count">—</div></div>
    <div class="stat"><div class="muted">Всего экземпляров</div><div class="number" id="copy-count">—</div></div>
    <div class="stat"><div class="muted">Сейчас на руках</div><div class="number" id="loan-count">—</div></div>
  </section>
  <div class="layout">
    <div>
      <section class="panel">
        <h2>Добавить книгу</h2>
        <form id="book-form">
          <label for="title">Название *</label>
          <input id="title" name="title" required maxlength="250" placeholder="Например, Мастер и Маргарита">
          <label for="author">Автор *</label>
          <input id="author" name="author" required maxlength="200" placeholder="М. А. Булгаков">
          <label for="year">Год издания</label>
          <input id="year" name="year" type="number" min="0" max="2100" placeholder="1967">
          <label for="isbn">ISBN (необязательно)</label>
          <input id="isbn" name="isbn" maxlength="20" placeholder="978-5-...">
          <label for="copies_total">Количество экземпляров *</label>
          <input id="copies_total" name="copies_total" type="number" min="0" max="100000" value="1" required>
          <button class="submit" type="submit">Добавить в каталог</button>
        </form>
      </section>
      <section class="panel">
        <h2>Выдать книгу читателю</h2>
        <form id="loan-form">
          <label for="loan-book">Книга *</label>
          <select id="loan-book" name="book_id" required>
            <option value="">Загрузка списка…</option>
          </select>
          <label for="reader">Имя читателя *</label>
          <input id="reader" name="reader_name" required maxlength="200" placeholder="Имя и фамилия">
          <button class="submit" type="submit">Оформить выдачу</button>
        </form>
      </section>
    </div>
    <div>
      <section class="panel">
        <div class="toolbar">
          <h2>Каталог книг</h2>
          <button class="secondary small" id="refresh" type="button">Обновить</button>
        </div>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Книга</th><th>Год</th><th>В наличии</th><th>Статус</th><th></th></tr></thead>
            <tbody id="books-table"><tr><td colspan="5" class="empty">Загрузка каталога…</td></tr></tbody>
          </table>
        </div>
      </section>
      <section class="panel">
        <div class="toolbar">
          <h2>Активные выдачи</h2>
          <span class="muted">Книги, которые ещё не вернули</span>
        </div>
        <div id="loans-list"><div class="empty">Загрузка выдач…</div></div>
      </section>
    </div>
  </div>
  <footer>Система учёта книг · Данные сохраняются в PostgreSQL</footer>
</main>
<script>
  const $ = (id) => document.getElementById(id);
  function showMessage(text, type = "ok") {
    const box = $("message");
    box.textContent = text;
    box.className = "message " + type;
    window.scrollTo({ top: 0, behavior: "smooth" });
    window.setTimeout(() => { box.className = "message"; }, 5000);
  }
  async function api(url, options = {}) {
    const response = await fetch(url, {
      headers: { "Content-Type": "application/json", ...(options.headers || {}) },
      ...options
    });
    if (!response.ok) {
      let detail = "Не удалось выполнить операцию.";
      try{
        const body = await response.json();
        detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail || body);
      } catch (_) {}
      throw new Error(detail);
    }
    if (response.status === 204) return null;
    return response.json();
  }
  function esc(value) {
    return String(value ?? "").replace(/[&<>"']/g, ch => ({
      "&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;", "'":"&#39;"
    })[ch]);
  }
  async function refreshAll() {
    try{
      const [books, loans] = await Promise.all([
        api("/books"),
        api("/loans?active_only=true")
      ]);
      $("book-count").textContent = books.length;
      $("copy-count").textContent = books.reduce((sum, b) => sum + b.copies_total, 0);
      $("loan-count").textContent = loans.length;
      $("books-table").innerHTML = books.length ? books.map(book => {
        const available = book.copies_available > 0;
        return `<tr>
          <td>${esc(book.title)}<div class="muted">${esc(book.author)}${book.isbn ? " · ISBN " + esc(book.isbn) : ""}</div></td>
          <td>${book.year ?? "—"}</td>
          <td class="availability">${book.copies_available} / ${book.copies_total}</td>
          <td><span class="status ${available ? "" : "out"}">${available ? "В наличии" : "Нет в наличии"}</span></td>
          <td><button class="danger small" type="button" onclick="deleteBook(${book.id})">Удалить</button></td>
        </tr>`;
      }).join("") : '<tr><td colspan="5" class="empty">Каталог пока пуст. Добавьте первую книгу с помощью формы.</td></tr>';
      const availableBooks = books.filter(b => b.copies_available > 0);
      $("loan-book").innerHTML = '<option value="">Выберите книгу</option>' +
        availableBooks.map(b => `<option value="${b.id}">${esc(b.title)} — ${esc(b.author)} (доступно: ${b.copies_available})</option>`).join("");
      if (!availableBooks.length) {
        $("loan-book").innerHTML = '<option value="">Нет доступных книг</option>';
      }
      $("loans-list").innerHTML = loans.length ? loans.map(loan => `
        <div class="loan-row">
          <div>
            <div class="loan-title">${esc(loan.book_title)}</div>
            <div class="loan-meta">Читатель: ${esc(loan.reader_name)} · Выдана: ${esc(loan.loan_date)}</div>
          </div>
          <button class="secondary small" type="button" onclick="returnBook(${loan.id})">Отметить возврат</button>
        </div>`).join("") : '<div class="empty">Сейчас нет книг на руках у читателей.</div>';
    } catch (error) {
      showMessage("Не удалось загрузить данные: " + error.message, "error");
    }
  }
  $("book-form").addEventListener("submit", async event => {
      event.preventDefault();
      const bookForm = event.currentTarget;
      const form = new FormData(bookForm);
      const payload = {
          title: String(form.get("title")).trim(),
          author: String(form.get("author")).trim(),
          year: form.get("year") ? Number(form.get("year")) : null,
          isbn: String(form.get("isbn")).trim() || null,
          copies_total: Number(form.get("copies_total"))
      };
      try{
          await api("/books", {
              method: "POST",
              body: JSON.stringify(payload)
          });
          bookForm.reset();
          $("copies_total").value = "1";
          showMessage("Книга добавлена в каталог.");
          await refreshAll();
      } catch (error) {
          showMessage(
              "Не удалось добавить книгу: " + error.message,
              "error");
      }
  });
  $("loan-form").addEventListener("submit", async event => {
      event.preventDefault();
      // Сохраняем ссылку на форму до выполнения асинхронных операций.
      const loanForm = event.currentTarget;
      const form = new FormData(loanForm);
      const payload = {
          book_id: Number(form.get("book_id")),
          reader_name: String(form.get("reader_name")).trim()
      };
      try{
          await api("/loans", {
              method: "POST",
              body: JSON.stringify(payload)
          });
          loanForm.reset();
          showMessage("Выдача оформлена.");
          await refreshAll();
      } catch (error) {
          showMessage(
              "Не удалось оформить выдачу: " + error.message,
              "error");
      }
  });
  async function returnBook(id) {
    if (!confirm("Подтвердить возврат книги?")) return;
    try{
      await api(`/loans/${id}/return`, { method: "POST" });
      showMessage("Возврат зарегистрирован.");
      await refreshAll();
    } catch (error) {
      showMessage("Не удалось оформить возврат: " + error.message, "error");
    }
  }
  async function deleteBook(id) {
    if (!confirm("Удалить книгу из каталога? Книгу с историей выдач удалить нельзя.")) return;
    try{
      await api(`/books/${id}`, { method: "DELETE" });
      showMessage("Книга удалена.");
      await refreshAll();
    } catch (error) {
      showMessage("Не удалось удалить книгу: " + error.message, "error");
    }
  }
  $("refresh").addEventListener("click", refreshAll);
  refreshAll();
</script>
</body>
</html>
""")

@app.post("/books", response_model=BookOut, status_code=201, tags=["Книги"])
def create_book(payload: BookCreate, db: Session = Depends(get_db)):
    values = payload.model_dump()
    values["title"] = values["title"].strip()
    values["author"] = values["author"].strip()
    values["isbn"] = values["isbn"].strip() or None if values["isbn"] else None
    book = Book(
        **values,
        copies_available=values["copies_total"],
    )
    db.add(book)
    try:
        db.commit()
        db.refresh(book)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Книга с таким ISBN уже существует.")
    return book
@app.get("/books", response_model=list[BookOut], tags=["Книги"])
def list_books(db: Session = Depends(get_db)):
    return db.scalars(select(Book).order_by(Book.title, Book.author)).all()
@app.get("/books/{book_id}", response_model=BookOut, tags=["Книги"])
def get_book(book_id: int, db: Session = Depends(get_db)):
    book = db.get(Book, book_id)
    if not book:
        raise HTTPException(status_code=404, detail="Книга не найдена.")
    return book
@app.patch("/books/{book_id}", response_model=BookOut, tags=["Книги"])
def update_book(book_id: int, payload: BookUpdate, db: Session = Depends(get_db)):
    book = db.get(Book, book_id)
    if not book:
        raise HTTPException(status_code=404, detail="Книга не найдена.")
    changes = payload.model_dump(exclude_unset=True)
    if "copies_total" in changes:
        new_total = changes["copies_total"]
        currently_loaned = book.copies_total - book.copies_available
        if new_total < currently_loaned:
            raise HTTPException(
                status_code=409,
                detail=f"Нельзя установить {new_total} экземпляров: {currently_loaned} уже выдано читателям.",
            )
        book.copies_total = new_total
        book.copies_available = new_total - currently_loaned
    for field, value in changes.items():
        if field == "copies_total":
            continue
        if isinstance(value, str):
            value = value.strip()
        if field == "isbn" and not value:
            value = None
        setattr(book, field, value)

    try:
        db.commit()
        db.refresh(book)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Книга с таким ISBN уже существует.")
    return book
@app.delete("/books/{book_id}", status_code=204, tags=["Книги"])
def delete_book(book_id: int, db: Session = Depends(get_db)):
    book = db.get(Book, book_id)
    if not book:
        raise HTTPException(status_code=404, detail="Книга не найдена.")
    if db.scalar(select(Loan.id).where(Loan.book_id == book_id).limit(1)) is not None:
        raise HTTPException(
            status_code=409,
            detail="Нельзя удалить книгу: у неё есть история выдач. Это нужно для сохранения учётных данных.",)
    db.delete(book)
    db.commit()
    return None
@app.post("/loans", response_model=LoanOut, status_code=201, tags=["Выдача и возврат"])
def create_loan(payload: LoanCreate, db: Session = Depends(get_db)):
    book = db.get(Book, payload.book_id)
    if not book:
        raise HTTPException(status_code=404, detail="Книга не найдена.")
    if book.copies_available < 1:
        raise HTTPException(status_code=409, detail="Нет доступных экземпляров этой книги.")
    reader_name = payload.reader_name.strip()
    if not reader_name:
        raise HTTPException(status_code=422, detail="Укажите имя читателя.")
    book.copies_available -= 1
    loan = Loan(book_id=book.id, reader_name=reader_name, loan_date=date.today())
    db.add(loan)
    db.commit()
    db.refresh(loan)
    return LoanOut(
        id=loan.id,
        book_id=loan.book_id,
        reader_name=loan.reader_name,
        loan_date=loan.loan_date,
        returned_at=loan.returned_at,
        book_title=book.title,
    )
@app.get("/loans", response_model=list[LoanOut], tags=["Выдача и возврат"])
def list_loans(
    active_only: bool = Query(default=True, description="Показывать только невозвращённые книги"),
    db: Session = Depends(get_db),
):
    statement = select(Loan, Book.title).join(Book, Loan.book_id == Book.id)
    if active_only:
        statement = statement.where(Loan.returned_at.is_(None))
    statement = statement.order_by(Loan.loan_date.desc(), Loan.id.desc())
    rows = db.execute(statement).all()
    return [
        LoanOut(
            id=loan.id,
            book_id=loan.book_id,
            reader_name=loan.reader_name,
            loan_date=loan.loan_date,
            returned_at=loan.returned_at,
            book_title=book_title,
        )
        for loan, book_title in rows
    ]
@app.post("/loans/{loan_id}/return", response_model=LoanOut, tags=["Выдача и возврат"])
def return_loan(loan_id: int, db: Session = Depends(get_db)):
    loan = db.get(Loan, loan_id)
    if not loan:
        raise HTTPException(status_code=404, detail="Выдача не найдена.")
    if loan.returned_at is not None:
        raise HTTPException(status_code=409, detail="Эта книга уже отмечена как возвращённая.")
    book = db.get(Book, loan.book_id)
    if not book:
        raise HTTPException(status_code=404, detail="Книга, связанная с выдачей, не найдена.")
    loan.returned_at = datetime.now()
    book.copies_available = min(book.copies_available + 1, book.copies_total)
    db.commit()
    db.refresh(loan)
    return LoanOut(
        id=loan.id,
        book_id=loan.book_id,
        reader_name=loan.reader_name,
        loan_date=loan.loan_date,
        returned_at=loan.returned_at,
        book_title=book.title,
    )
