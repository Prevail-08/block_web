(function () {
  document.querySelectorAll('form').forEach(function (form) {
    form.addEventListener('submit', function (e) {
      var submitter = e.submitter;
      if (submitter && submitter.name === '_delete') {
        if (!confirm('Are you sure you want to delete this item?')) {
          e.preventDefault();
        }
      }
    });
  });
})();
