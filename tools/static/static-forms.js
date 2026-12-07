/*
 * Sends the site's forms to Google Forms.
 *
 * The forms' script submits with jQuery.ajax. This registers a jQuery transport that catches
 * exactly that request, posts the fields to the Google Form configured for that form (see
 * tools/forms.json), and answers in the JSON shape the forms' script expects. The form then
 * shows its own spinner, success message and field errors as usual.
 *
 * Config: <script id="static-forms-config" type="application/json">, written by tools/google_form.py.
 */
(function () {
  'use strict';
  var cfgEl = document.getElementById('static-forms-config');
  if (!cfgEl || !window.jQuery) return;
  var forms = JSON.parse(cfgEl.textContent).forms || {};

  // The forms' default messages.
  var MSG = {
    success: 'Your submission was successful.',
    error: 'Your submission failed because of an error.',
    invalid: 'Your submission failed because the form is invalid.',
    captcha: 'The Captcha field cannot be blank. Please enter a value.'
  };

  function formElement(formId) {
    var hidden = document.querySelector('input[name="form_id"][value="' + formId + '"]');
    return hidden && hidden.form;
  }

  jQuery.ajaxTransport('+*', function (options) {
    var fd = options.data;
    if (!(fd instanceof FormData) || fd.get('action') !== 'elementor_pro_forms_send_form') return undefined;

    return {
      send: function (_headers, done) {
        var reply = function (body) { done(200, 'success', { text: JSON.stringify(body) }); };
        var fail = function (message, errors) {
          reply({ success: false, data: { message: message, errors: errors || {}, data: [] } });
        };
        var cfg = forms[fd.get('form_id')];
        if (!cfg || !cfg.action) return fail(MSG.error);

        // The reCAPTCHA tick-box must be ticked, as before.
        if (fd.has('g-recaptcha-response') && !fd.get('g-recaptcha-response')) {
          var errors = {};
          var el = formElement(fd.get('form_id'));
          var box = el && el.querySelector('.elementor-field-type-recaptcha .elementor-field');
          if (box) errors[box.id.replace(/^form-field-/, '')] = MSG.captcha;
          return fail(MSG.invalid, errors);
        }

        var body = new URLSearchParams();
        Object.keys(cfg.fields).forEach(function (name) {
          var value = fd.get('form_fields[' + name + ']');
          if (typeof value === 'string') body.append(cfg.fields[name], value);
        });

        // Google Forms sends no CORS headers, so the reply is opaque: a resolved fetch means
        // the request reached Google; a network failure rejects it.
        fetch(cfg.action, { method: 'POST', mode: 'no-cors', body: body })
          .then(function () { reply({ success: true, data: { message: cfg.success || MSG.success, data: [] } }); })
          .catch(function () { fail(MSG.error); });
      },
      abort: function () {}
    };
  });
})();
