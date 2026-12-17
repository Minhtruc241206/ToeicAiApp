
        const state = {
            apiKey: '',
            vocabList: [],
            quizData: [], // Format from Gemini API
            userAnswers: {}, // { qIndex: optIndex }
        };

        // --- DOM Elements ---
        const views = {
            setup: document.getElementById('view-setup'),
            loading: document.getElementById('view-loading'),
            quiz: document.getElementById('view-quiz'),
            results: document.getElementById('view-results')
        };
        const inputApiKey = document.getElementById('api-key-input');
        const inputVocab = document.getElementById('vocab-input');
        const btnGenerate = document.getElementById('btn-generate');
        const quizContainer = document.getElementById('quiz-container');
        const btnFinish = document.getElementById('btn-finish');
        const toastContainer = document.getElementById('toast-container');

        // --- Event Listeners (guarded so main.js never throws on other pages) ---
        const btnRestart = document.getElementById('btn-restart');
        const vocabWordCountEl = document.getElementById('vocab-word-count');

        if (btnGenerate) btnGenerate.addEventListener('click', startQuizGeneration);
        if (btnFinish) btnFinish.addEventListener('click', showResultsView);
        if (btnRestart) btnRestart.addEventListener('click', resetApp);

        function updateVocabCount() {
            if (!vocabWordCountEl || !inputVocab) return;
            const count = inputVocab.value.trim()
                ? inputVocab.value.split(/[\n,]+/).map(w => w.trim()).filter(Boolean).length
                : 0;
            vocabWordCountEl.textContent = `${count} từ`;
        }
        if (inputVocab) {
            inputVocab.addEventListener('input', updateVocabCount);
        }

        // --- Multi-select Topic Dropdown (50+ TOEIC Topics) ---
        const msWrap = document.getElementById('topic-multiselect');
        const msTrigger = document.getElementById('topic-dropdown-trigger');
        const msPanel = document.getElementById('topic-dropdown-panel');
        const msChevron = document.getElementById('topic-dropdown-chevron');
        const msLabel = document.getElementById('topic-dropdown-label');
        const msSearch = document.getElementById('topic-dropdown-search');
        const msClearAll = document.getElementById('topic-clear-all');
        const msChips = document.getElementById('selected-topic-chips');
        const msBadge = document.getElementById('selected-topics-badge');

        if (msWrap && msTrigger && msPanel) {
            const checkboxes = Array.from(msWrap.querySelectorAll('.topic-checkbox'));
            const rows = Array.from(msWrap.querySelectorAll('.topic-opt-row'));
            const normVi = s => (s || '').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/đ/g, 'd');

            function syncSelectedTopics() {
                const checked = checkboxes.filter(cb => cb.checked);
                if (msBadge) msBadge.textContent = `${checked.length} chủ đề`;
                if (msLabel) {
                    msLabel.textContent = checked.length
                        ? `Đã chọn ${checked.length} chủ đề: ${checked.slice(0, 2).map(c => c.dataset.title).join(', ')}${checked.length > 2 ? ` +${checked.length - 2}` : ''}`
                        : 'Bấm để chọn chủ đề từ vựng TOEIC (hỗ trợ chọn nhiều)...';
                }

                if (msChips) {
                    msChips.replaceChildren();
                    checked.forEach(cb => {
                        const chip = document.createElement('span');
                        chip.className = 'inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-teal-50 text-teal-800 border border-teal-200 text-xs font-bold';
                        chip.innerHTML = `<span>${cb.dataset.title}</span><button type="button" class="cursor-pointer hover:text-orange-600 font-extrabold ml-0.5" aria-label="Bỏ chọn">×</button>`;
                        chip.querySelector('button').addEventListener('click', () => {
                            cb.checked = false;
                            syncSelectedTopics();
                        });
                        msChips.appendChild(chip);
                    });
                }

                if (inputVocab) {
                    const allWords = [];
                    const seen = new Set();
                    checked.forEach(cb => {
                        (cb.dataset.words || '').split(',').forEach(w => {
                            const clean = w.trim();
                            if (clean && !seen.has(clean.toLowerCase())) {
                                seen.add(clean.toLowerCase());
                                allWords.push(clean);
                            }
                        });
                    });
                    inputVocab.value = allWords.join(', ');
                    updateVocabCount();
                }
            }

            msTrigger.addEventListener('click', () => {
                const isOpen = !msPanel.classList.contains('hidden');
                msPanel.classList.toggle('hidden', isOpen);
                if (msChevron) msChevron.classList.toggle('rotate-180', !isOpen);
                if (!isOpen && msSearch) setTimeout(() => msSearch.focus(), 50);
            });

            document.addEventListener('click', e => {
                if (!msWrap.contains(e.target)) {
                    msPanel.classList.add('hidden');
                    if (msChevron) msChevron.classList.remove('rotate-180');
                }
            });

            checkboxes.forEach(cb => cb.addEventListener('change', syncSelectedTopics));

            if (msClearAll) {
                msClearAll.addEventListener('click', () => {
                    checkboxes.forEach(cb => { cb.checked = false; });
                    syncSelectedTopics();
                });
            }

            if (msSearch) {
                msSearch.addEventListener('input', e => {
                    const q = normVi(e.target.value.trim());
                    rows.forEach(row => {
                        row.classList.toggle('hidden', !normVi(row.dataset.search).includes(q));
                    });
                });
            }
        }

        // --- Global Delightful Visual Effects: Click Ripple + Confetti Celebration ---
        const _prefersReducedMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

        if (!_prefersReducedMotion) {
            document.addEventListener('pointerdown', e => {
                const target = e.target.closest('button, a.studio-btn-primary, .quiz-option, .dash-quiz-opt');
                if (!target || target.disabled) return;
                const rect = target.getBoundingClientRect();
                if (rect.width < 24 || rect.height < 24) return;
                const pos = getComputedStyle(target).position;
                if (pos === 'static') target.style.position = 'relative';
                target.style.overflow = 'hidden';

                const ripple = document.createElement('span');
                ripple.className = 'ui-click-ripple';
                const size = Math.max(rect.width, rect.height) * 1.4;
                ripple.style.width = ripple.style.height = `${size}px`;
                ripple.style.left = `${e.clientX - rect.left - size / 2}px`;
                ripple.style.top = `${e.clientY - rect.top - size / 2}px`;
                target.appendChild(ripple);
                setTimeout(() => ripple.remove(), 550);
            });
        }

        window.launchConfetti = function launchConfetti(particleCount = 75) {
            if (_prefersReducedMotion) return;
            const canvas = document.createElement('canvas');
            canvas.style.cssText = 'position:fixed;inset:0;width:100vw;height:100vh;pointer-events:none;z-index:9999;';
            document.body.appendChild(canvas);
            const ctx = canvas.getContext('2d');
            const dpr = window.devicePixelRatio || 1;
            canvas.width = window.innerWidth * dpr;
            canvas.height = window.innerHeight * dpr;
            ctx.scale(dpr, dpr);

            const colors = ['#0f766e', '#f97316', '#fbbf24', '#10b981', '#06b6d4', '#fb7185'];
            const pieces = Array.from({ length: particleCount }, () => ({
                x: window.innerWidth * (0.2 + Math.random() * 0.6),
                y: window.innerHeight * 0.35 + (Math.random() - 0.5) * 60,
                vx: (Math.random() - 0.5) * 12,
                vy: -Math.random() * 11 - 4,
                size: 6 + Math.random() * 6,
                rot: Math.random() * Math.PI * 2,
                vrot: (Math.random() - 0.5) * 0.25,
                color: colors[Math.floor(Math.random() * colors.length)],
                life: 1,
            }));

            let frame = 0;
            function tick() {
                frame++;
                ctx.clearRect(0, 0, window.innerWidth, window.innerHeight);
                let alive = false;
                pieces.forEach(p => {
                    p.x += p.vx;
                    p.y += p.vy;
                    p.vy += 0.34;
                    p.vx *= 0.99;
                    p.rot += p.vrot;
                    p.life -= 0.012;
                    if (p.life > 0 && p.y < window.innerHeight + 30) {
                        alive = true;
                        ctx.save();
                        ctx.globalAlpha = Math.max(0, p.life);
                        ctx.translate(p.x, p.y);
                        ctx.rotate(p.rot);
                        ctx.fillStyle = p.color;
                        ctx.fillRect(-p.size / 2, -p.size / 3, p.size, p.size * 0.65);
                        ctx.restore();
                    }
                });
                if (alive && frame < 140) requestAnimationFrame(tick);
                else canvas.remove();
            }
            requestAnimationFrame(tick);
        };

        // --- Utility ---
        function switchView(viewName) {
            Object.values(views).forEach(el => el.classList.add('hidden'));
            views[viewName].classList.remove('hidden');
        }

        function showToast(message, type = 'error') {
            const toast = document.createElement('div');
            const bgColor = type === 'error' ? 'bg-red-500' : 'bg-green-500';
            toast.className = `${bgColor} text-white px-4 py-3 rounded-lg shadow-lg text-sm font-medium transition-all duration-300 transform translate-y-[-20px] opacity-0`;
            toast.textContent = message;
            toastContainer.appendChild(toast);

            // Animate in
            requestAnimationFrame(() => {
                toast.classList.remove('translate-y-[-20px]', 'opacity-0');
            });

            // Remove after delay
            setTimeout(() => {
                toast.classList.add('opacity-0');
                setTimeout(() => toast.remove(), 300);
            }, 4000);
        }

        // --- Core Logic (Calls secure backend /api/generate-quiz using server GEMINI_API_KEY) ---
        async function startQuizGeneration() {
            const rawText = inputVocab ? inputVocab.value.trim() : '';

            if (!rawText) {
                showToast("Vui lòng chọn ít nhất 1 chủ đề hoặc nhập danh sách từ vựng.");
                if (inputVocab) inputVocab.focus();
                return;
            }

            state.vocabList = rawText.split(/[\n,]+/).map(w => w.trim()).filter(w => w.length > 0);

            if (state.vocabList.length < 4) {
                showToast("Vui lòng chọn hoặc nhập ít nhất 4 từ vựng để tạo đủ 4 đáp án.");
                return;
            }

            switchView('loading');

            try {
                await fetchFromGeminiAPI();
                if (state.quizData && state.quizData.length > 0) {
                    renderQuiz();
                } else {
                    throw new Error("Không nhận được câu hỏi nào từ AI.");
                }
            } catch (error) {
                console.error("Quiz Gen Error:", error);
                showToast(`Lỗi: ${error.message}`);
                switchView('setup');
            }
        }

        async function fetchFromGeminiAPI() {
            const response = await fetch('/api/generate-quiz', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ vocabList: state.vocabList }),
            });

            const data = await response.json();
            if (!response.ok) {
                throw new Error(data.error || "Không thể tạo đề lúc này.");
            }
            state.quizData = data.questions || [];
            state.quizData.sort(() => Math.random() - 0.5);
        }

        function renderQuiz() {
            state.userAnswers = {};
            quizContainer.innerHTML = '';
            document.getElementById('total-q-count').textContent = state.quizData.length;
            updateProgress();

            state.quizData.forEach((q, qIndex) => {
                const card = document.createElement('div');
                card.className = 'bg-white rounded-xl shadow-sm border border-slate-200 p-6';
                card.id = `question-card-${qIndex}`;

                // Question Text
                const qText = document.createElement('h3');
                qText.className = 'text-lg font-medium text-slate-800 mb-5 leading-relaxed';
                qText.innerHTML = `<span class="text-indigo-600 font-bold mr-2">Q${qIndex + 1}.</span> ${q.question}`;
                card.appendChild(qText);

                // Options Container
                const optionsGrid = document.createElement('div');
                optionsGrid.className = 'grid grid-cols-1 sm:grid-cols-2 gap-4';

                q.options.forEach((optStr, optIndex) => {
                    const optEl = document.createElement('div');
                    const letter = String.fromCharCode(65 + optIndex); // A, B, C, D

                    optEl.className = 'quiz-option bg-white border-2 border-slate-200 rounded-lg p-4 flex items-center cursor-pointer';
                    optEl.innerHTML = `
                        <div class="option-box">${letter}</div>
                        <span class="font-medium flex-grow text-slate-700">${optStr}</span>
                        <div class="status-icon ml-3 hidden font-bold text-lg"></div>
                    `;

                    // Click handler
                    optEl.addEventListener('click', () => handleOptionClick(qIndex, optIndex, optEl));

                    optionsGrid.appendChild(optEl);
                });

                card.appendChild(optionsGrid);
                quizContainer.appendChild(card);
            });

            // Reset button
            btnFinish.disabled = true;
            btnFinish.className = "bg-slate-300 text-slate-500 cursor-not-allowed font-bold py-4 px-10 rounded-xl shadow-sm transition-colors text-lg";

            switchView('quiz');
            window.scrollTo(0, 0);
        }

        function handleOptionClick(qIndex, selectedOptIndex, clickedElement) {
            // Prevent changing answer once selected
            if (state.userAnswers[qIndex] !== undefined) return;

            state.userAnswers[qIndex] = selectedOptIndex;
            const qData = state.quizData[qIndex];
            const isCorrect = (selectedOptIndex === qData.correctIndex);

            // Lock all options for this question
            const card = document.getElementById(`question-card-${qIndex}`);
            const allOptions = card.querySelectorAll('.quiz-option');

            allOptions.forEach(opt => {
                opt.classList.add('answered'); // Prevents hover styles
            });

            // Handle UI styling for selected item
            const statusIcon = clickedElement.querySelector('.status-icon');
            statusIcon.classList.remove('hidden');

            if (isCorrect) {
                clickedElement.classList.add('correct');
                statusIcon.innerHTML = '✓';
            } else {
                clickedElement.classList.add('incorrect');
                statusIcon.innerHTML = '✗';

                // Highlight the actual correct answer in green
                const correctElement = allOptions[qData.correctIndex];
                correctElement.classList.add('correct');
                const correctIcon = correctElement.querySelector('.status-icon');
                correctIcon.innerHTML = '✓';
                correctIcon.classList.remove('hidden');
            }

            updateProgress();
        }

        function updateProgress() {
            const answered = Object.keys(state.userAnswers).length;
            const total = state.quizData.length;
            document.getElementById('current-q-count').textContent = answered;
            const bar = document.getElementById('quiz-progress-bar');
            if (bar && total > 0) {
                bar.style.width = `${Math.round((answered / total) * 100)}%`;
            }

            if (answered === total) {
                btnFinish.disabled = false;
                btnFinish.className = "inline-flex items-center justify-center gap-2 bg-orange-500 hover:bg-orange-600 text-white cursor-pointer font-extrabold py-3.5 px-8 rounded-2xl border-b-4 border-orange-700 shadow-lg shadow-orange-500/25 transition text-base";
            }
        }

        function showResultsView() {
            let correctCount = 0;
            const explanationsHtml = [];

            state.quizData.forEach((q, index) => {
                const userChoice = state.userAnswers[index];
                const isCorrect = userChoice === q.correctIndex;

                if (isCorrect) correctCount++;

                // Build explanation card for ALL questions (so user learns from both correct/incorrect)
                const userWord = userChoice !== undefined ? q.options[userChoice] : "None";
                const correctWord = q.options[q.correctIndex];
                const borderClass = isCorrect ? 'border-green-200' : 'border-red-200';
                const headerBg = isCorrect ? 'bg-green-50' : 'bg-red-50';
                // Lấp đáp án đúng vào chỗ trống để AI đọc thành câu hoàn chỉnh
const fullSentence = q.question.replace(/_+/g, correctWord);
const safeSentence = fullSentence.replace(/'/g, "\\'").replace(/"/g, "&quot;");
                explanationsHtml.push(`
                    <div class="bg-white rounded-xl shadow-sm border ${borderClass} overflow-hidden">
                        <div class="p-5 border-b border-slate-100 ${headerBg}">
                            <p class="font-medium text-slate-900 mb-3 text-lg"><span class="font-bold mr-2 ${isCorrect ? 'text-green-600' : 'text-red-500'}">Q${index + 1}.</span>${q.question}</p>
                            <!-- KHU VỰC NÚT NGHE AUDIO -->
    <div class="flex flex-wrap items-center gap-2.5 mb-4">
        <button onclick="playAudio('${safeSentence}', 'US')" class="cursor-pointer inline-flex items-center gap-1.5 px-3 py-1.5 bg-white hover:bg-blue-50 text-slate-700 hover:text-blue-700 rounded-lg text-xs font-bold transition border border-slate-200 hover:border-blue-300 shadow-sm">
            <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15.536 8.464a5 5 0 010 7.072m2.828-9.9a9 9 0 010 12.728M5.586 15H4a1 1 0 01-1-1v-4a1 1 0 011-1h1.586l4.707-4.707C10.923 3.663 12 4.109 12 5v14c0 .891-1.077 1.337-1.707.707L5.586 15z"></path></svg>
            <span>Nghe giọng US</span>
        </button>
        <button onclick="playAudio('${safeSentence}', 'UK')" class="cursor-pointer inline-flex items-center gap-1.5 px-3 py-1.5 bg-white hover:bg-emerald-50 text-slate-700 hover:text-emerald-700 rounded-lg text-xs font-bold transition border border-slate-200 hover:border-emerald-300 shadow-sm">
            <svg class="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15.536 8.464a5 5 0 010 7.072m2.828-9.9a9 9 0 010 12.728M5.586 15H4a1 1 0 01-1-1v-4a1 1 0 011-1h1.586l4.707-4.707C10.923 3.663 12 4.109 12 5v14c0 .891-1.077 1.337-1.707.707L5.586 15z"></path></svg>
            <span>Nghe giọng UK</span>
        </button>
    </div>
                            <div class="flex flex-col sm:flex-row gap-4 text-sm mt-4">
                                <div class="flex items-center px-4 py-2 rounded-lg border ${isCorrect ? 'bg-green-100 border-green-300 text-green-800' : 'bg-red-100 border-red-300 text-red-800'}">
                                    <span class="mr-2">${isCorrect ? '✓ You answered:' : '✗ You answered:'}</span> <span class="font-bold">${userWord}</span>
                                </div>

                                ${!isCorrect ? `
                                <div class="flex items-center bg-green-100 border border-green-300 text-green-800 px-4 py-2 rounded-lg">
                                    <span class="mr-2">✓ Correct:</span> <span class="font-bold">${correctWord}</span>
                                </div>` : ''}

                            </div>
                        </div>
                        <div class="p-5 space-y-4 text-sm text-slate-700 bg-slate-50">
                            <div>
                                <h4 class="font-bold text-slate-900 uppercase text-xs tracking-wider mb-2 flex items-center gap-2">
                                    <svg class="w-4 h-4 text-indigo-500" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M3 5h12M9 3v2m1.048 9.5A18.022 18.022 0 016.412 9m6.088 9h7M11 21l5-10 5 10M12.751 5C11.783 10.77 8.07 15.61 3 18.129"></path></svg>
                                    Translation
                                </h4>
                                <p class="italic text-slate-600 bg-white p-3 rounded border border-slate-200">${q.translation}</p>
                            </div>
                            <div>
                                <h4 class="font-bold text-slate-900 uppercase text-xs tracking-wider mb-2 flex items-center gap-2">
                                    <svg class="w-4 h-4 text-amber-500" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"></path></svg>
                                    Explanation
                                </h4>
                                <p class="leading-relaxed bg-white p-3 rounded border border-slate-200">${q.explanation}</p>
                            </div>
                        </div>
                    </div>
                `);
            });

            const total = state.quizData.length;
            const accuracy = Math.round((correctCount / total) * 100);

            // Update stats
            document.getElementById('res-total').textContent = total;
            document.getElementById('res-correct').textContent = correctCount;
            document.getElementById('res-incorrect').textContent = total - correctCount;
            document.getElementById('res-accuracy').textContent = `${accuracy}%`;

            // Inject explanations
            document.getElementById('mistakes-container').innerHTML = `
                <h3 class="text-xl font-bold text-slate-900 mb-4 border-b pb-2">Detailed Review</h3>
                ${explanationsHtml.join('')}
            `;

            switchView('results');
            window.scrollTo(0, 0);
            if (accuracy >= 60 && typeof window.launchConfetti === 'function') {
                window.launchConfetti(85);
            }
        }

        function resetApp() {
            // Keep the API key in the input so user doesn't have to re-enter it
            state.quizData = [];
            state.userAnswers = {};
            inputVocab.value = '';
            switchView('setup');
            window.scrollTo(0, 0);
        }
        /**
         * HÀM PHÁT ÂM THANH (TEXT-TO-SPEECH)
         */
        // --- Global Mobile-Safe MP3 Audio Player (works on Android Chrome, iOS Safari/Chrome, Desktop) ---
        const _sharedTtsAudio = new Audio();
        _sharedTtsAudio.setAttribute('playsinline', '');
        _sharedTtsAudio.preload = 'none';

        function _fallbackWebSpeech(text, lang, rate) {
            if (!('speechSynthesis' in window)) return;
            try {
                if (window.speechSynthesis.speaking) window.speechSynthesis.cancel();
                if (window.speechSynthesis.paused) window.speechSynthesis.resume();
                const u = new SpeechSynthesisUtterance(text);
                u.lang = lang;
                u.rate = rate;
                u.pitch = 1.0;
                const voices = window.speechSynthesis.getVoices() || [];
                const target = lang.toLowerCase();
                const voice =
                    voices.find(v => v.lang && v.lang.toLowerCase() === target) ||
                    voices.find(v => v.lang && v.lang.toLowerCase().startsWith('en'));
                if (voice) u.voice = voice;
                window.speechSynthesis.speak(u);
            } catch (e) {}
        }

        window.playToeicAudio = function playToeicAudio(text, accent = 'en-US', rate = 1.0) {
            const cleanText = (text || '').trim();
            if (!cleanText) return;
            const normLang = (String(accent).toLowerCase() === 'uk' || String(accent).toLowerCase() === 'en-gb') ? 'en-GB' : 'en-US';
            const targetRate = rate < 0.8 ? 0.72 : (rate > 1.0 ? 1.0 : rate);
            const url = `/api/tts?text=${encodeURIComponent(cleanText)}&lang=${encodeURIComponent(normLang)}`;

            try {
                _sharedTtsAudio.pause();
                _sharedTtsAudio.currentTime = 0;
            } catch (e) {}

            _sharedTtsAudio.onerror = () => _fallbackWebSpeech(cleanText, normLang, targetRate);
            _sharedTtsAudio.onloadedmetadata = () => {
                try { _sharedTtsAudio.playbackRate = targetRate; } catch (e) {}
            };
            _sharedTtsAudio.src = url;
            try { _sharedTtsAudio.playbackRate = targetRate; } catch (e) {}

            const playPromise = _sharedTtsAudio.play();
            if (playPromise && typeof playPromise.catch === 'function') {
                playPromise.catch(() => _fallbackWebSpeech(cleanText, normLang, targetRate));
            }
        };

        function playAudio(text, accent) {
            const lang = accent === 'UK' ? 'en-GB' : 'en-US';
            window.playToeicAudio(text, lang, 0.95);
        }

