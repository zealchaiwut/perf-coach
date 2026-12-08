/* Settings date/time formatting (#2072): 6 Dec, h:mm:ss, never US/ISO. */
(function () {
  var D = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
  var M = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  function p2(n) { return String(n).padStart(2, '0'); }
  function dt(v) { var d = v instanceof Date ? v : new Date(v); return isNaN(d.getTime()) ? null : d; }
  window.SettingsFmt = {
    date: function (v) { var d = dt(v); return d ? d.getDate() + ' ' + M[d.getMonth()] : '—'; },
    dateYear: function (v) { var d = dt(v); return d ? d.getDate() + ' ' + M[d.getMonth()] + ' ' + d.getFullYear() : '—'; },
    time: function (v) { var d = dt(v); return d ? d.getHours() + ':' + p2(d.getMinutes()) + ':' + p2(d.getSeconds()) : '—'; },
    clock: function (v) { var d = dt(v); return d ? d.getHours() + ':' + p2(d.getMinutes()) : '—'; },
    dayClock: function (v) {
      var d = dt(v);
      return d ? D[d.getDay()] + ' ' + d.getDate() + ' ' + M[d.getMonth()] + ' ' + p2(d.getHours()) + ':' + p2(d.getMinutes()) : '—';
    },
    dateTime: function (v) { var d = dt(v); return d ? d.getDate() + ' ' + M[d.getMonth()] + ' ' + p2(d.getHours()) + ':' + p2(d.getMinutes()) : '—'; },
    ago: function (v) {
      var d = dt(v); if (!d) return '';
      var s = Math.floor((Date.now() - d.getTime()) / 1000);
      if (s < 60) return 'just now';
      if (s < 3600) return Math.floor(s / 60) + ' min ago';
      if (s < 86400) return Math.floor(s / 3600) + ' h ago';
      return Math.floor(s / 86400) + ' d ago';
    }
  };
})();
