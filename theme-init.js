// يُحدَّد الوضع (ليلي/نهاري) ويُطبَّق على <html> قبل رسم الصفحة لتفادي وميض لون خاطئ.
// ملف خارجي منفصل بسبب سياسة CSP (لا سكربتات inline).
(function(){
  try{
    var t = localStorage.getItem('qayam_theme');
    if(t!=='light' && t!=='dark'){
      t = (window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches) ? 'dark' : 'light';
    }
    document.documentElement.setAttribute('data-theme', t);
  }catch(e){}
})();
