
(function(){
    const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

    document.querySelectorAll('.toggle-password').forEach((button) => {
        button.addEventListener('click', () => {
            const target = document.getElementById(button.dataset.target);
            if (!target) return;
            const hidden = target.type === 'password';
            target.type = hidden ? 'text' : 'password';
            button.dataset.state = hidden ? 'shown' : 'hidden';
            button.setAttribute('aria-label', hidden ? 'Ocultar senha' : 'Mostrar senha');
        });
    });

    document.querySelectorAll('.auth-form[data-validate]').forEach((form) => {
        const mode = form.dataset.validate;
        const alertBox = document.getElementById('authAlert');

        form.addEventListener('submit', (event) => {
            const fields = Object.fromEntries(new FormData(form).entries());
            const values = Object.fromEntries(Object.entries(fields).map(([k,v]) => [k, String(v).trim()]));
            let error = '';

            const requiredFields = form.querySelectorAll('[required]');
            for (const field of requiredFields) {
                if (!String(field.value).trim()) {
                    error = 'Preencha os campos obrigatórios para continuar.';
                    break;
                }
            }

            if (!error && 'email' in values && !emailRegex.test(values.email)) {
                error = 'Digite um e-mail válido para continuar.';
            }

            if (!error && mode === 'cadastro') {
                if ((values.senha || '').length < 8) {
                    error = 'A senha precisa ter no mínimo 8 caracteres.';
                } else if (values.senha !== values.confirmar_senha) {
                    error = 'As senhas não conferem.';
                }
            }

            if (error) {
                event.preventDefault();
                if (alertBox) {
                    alertBox.textContent = error;
                    alertBox.style.display = 'block';
                }
                return;
            }

            if (alertBox) {
                alertBox.textContent = '';
                alertBox.style.display = 'none';
            }
        });
    });
})();
