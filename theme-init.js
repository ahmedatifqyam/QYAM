// يُحدَّد الثيم (نهاري/ليلي/ذهبي/تركواز/أزرق ملكي/أخضر زمردي/عنابي/رمادي أنيق) ويُطبَّق على <html> قبل رسم الصفحة لتفادي وميض لون خاطئ.
// ملف خارجي منفصل بسبب سياسة CSP (لا سكربتات inline).
(function(){
  try{
    var VALID = ['light','dark','gold','teal','royal','emerald','maroon','slate'];
    var t = localStorage.getItem('qayam_theme');
    if(VALID.indexOf(t)===-1){
      t = (window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches) ? 'dark' : 'light';
    }
    document.documentElement.setAttribute('data-theme', t);
  }catch(e){}
})();
