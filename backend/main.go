package main

import (
 "database/sql"
 "encoding/json"
 "html/template"
 "log"
 "net/http"
 "net/url"
 "os"
 "time"
 _ "github.com/lib/pq"
)

type Item struct {
 ID int `json:"id"`
 Name string `json:"name"`
}
func env(key, fallback string) string {
 if value := os.Getenv(key); value != "" { return value }
 return fallback
}
func main() {
 u := &url.URL{Scheme:"postgres", Host:env("DB_HOST","db")+":"+env("DB_PORT","5432"), Path:"/"+env("DB_NAME","appdb"), User:url.UserPassword(env("DB_USER","app"),os.Getenv("DB_PASSWORD"))}
 q:=u.Query(); q.Set("sslmode","disable"); q.Set("connect_timeout","3"); u.RawQuery=q.Encode()
 db,err:=sql.Open("postgres",u.String()); if err!=nil {log.Fatal("database configuration error")}; defer db.Close()
 page:=template.Must(template.ParseFiles("/app/static/index.html"))
 readItems:=func(r *http.Request)([]Item,error){
  rows,err:=db.QueryContext(r.Context(),"SELECT id,name FROM items ORDER BY id"); if err!=nil{return nil,err}; defer rows.Close()
  items:=[]Item{}; for rows.Next(){var it Item; if err:=rows.Scan(&it.ID,&it.Name);err!=nil{return nil,err};items=append(items,it)};return items,rows.Err()
 }
 mux:=http.NewServeMux()
 mux.HandleFunc("/health",func(w http.ResponseWriter,r *http.Request){if err:=db.PingContext(r.Context());err!=nil{http.Error(w,"database unavailable",503);return};w.Write([]byte("ok"))})
 mux.HandleFunc("/api/items",func(w http.ResponseWriter,r *http.Request){items,err:=readItems(r);if err!=nil{http.Error(w,"database unavailable",503);return};w.Header().Set("Content-Type","application/json; charset=utf-8");json.NewEncoder(w).Encode(items)})
 mux.Handle("/style.css",http.FileServer(http.Dir("/app/static")))
 mux.HandleFunc("/",func(w http.ResponseWriter,r *http.Request){if r.URL.Path!="/"{http.NotFound(w,r);return};items,err:=readItems(r);if err!=nil{http.Error(w,"database unavailable",503);return};w.Header().Set("Content-Type","text/html; charset=utf-8");if err:=page.Execute(w,items);err!=nil{log.Print("render failed")}})
 server:=&http.Server{Addr:":8080",Handler:mux,ReadHeaderTimeout:5*time.Second,ReadTimeout:10*time.Second,WriteTimeout:10*time.Second,IdleTimeout:60*time.Second}
 log.Print("listening on :8080");log.Fatal(server.ListenAndServe())
}
