let selectedFilePath = '';
    // 将选中的文件路径传输到指定input框
    function transferFilePath(inputId) {
        const input = document.getElementById(inputId);
        if (selectedFilePath) {
            input.value = selectedFilePath;
            // 微交互：闪一下高亮效果
            input.style.transition = '0.1s';
            input.style.borderColor = '#3b82f6';
            input.style.backgroundColor = '#eff6ff';
            setTimeout(() => {
                input.style.borderColor = '';
                input.style.backgroundColor = '';
            }, 400);
        } else {
            // 轻提醒：未选中任何文件
            const msg = document.createElement('div');
            msg.textContent = '⚠️ 请先在左侧文件树中选中一个文件';
            msg.style.position = 'fixed';
            msg.style.bottom = '20px';
            msg.style.left = '50%';
            msg.style.transform = 'translateX(-50%)';
            msg.style.backgroundColor = '#f1f5f9';
            msg.style.color = '#1e293b';
            msg.style.padding = '8px 18px';
            msg.style.borderRadius = '40px';
            msg.style.fontSize = '0.8rem';
            msg.style.zIndex = '999';
            msg.style.boxShadow = '0 4px 12px rgba(0,0,0,0.1)';
            msg.style.border = '1px solid #cbd5e1';
            document.body.appendChild(msg);
            setTimeout(() => msg.remove(), 1800);
        }
    }

    // 选中文件高亮 + 预览
    function selectFile(path) {
        // 移除所有选中样式
        const prevSelected = document.querySelector('.tree li.selected');
        if (prevSelected) prevSelected.classList.remove('selected');
        
        const newSelectedLi = document.querySelector(`.tree li[data-path="${path.replace(/"/g, '\\"')}"]`);
        if (newSelectedLi) {
            newSelectedLi.classList.add('selected');
        }
        selectedFilePath = path;
        
        // 检查是否支持预览
        const lowerPath = path.toLowerCase();
        if (lowerPath.endsWith('.yaml') || lowerPath.endsWith('.yml') || lowerPath.endsWith('.txt') || lowerPath.endsWith('.md')) {
            loadFileContent(path);
        } else {
            hideFilePreview();
            showPlaceholderWithMessage(`不支持预览此文件类型 (${path.split('.').pop() || '未知'})，仅支持 YAML/TXT/MD`);
        }
    }
    
    function showPlaceholderWithMessage(msg) {
        const previewArea = document.getElementById('file-preview');
        const placeholder = document.getElementById('preview-placeholder');
        previewArea.classList.remove('show');
        if (placeholder) {
            placeholder.style.display = 'flex';
            placeholder.innerHTML = `<span style="font-size:2rem;">📄</span><span>${escapeHtml(msg)}</span>`;
        }
    }
    
    async function loadFileContent(filePath) {
        const previewArea = document.getElementById('file-preview');
        const previewHeader = document.getElementById('preview-header');
        const previewContent = document.getElementById('preview-content');
        const placeholder = document.getElementById('preview-placeholder');
        
        if (placeholder) placeholder.style.display = 'none';
        previewArea.classList.add('show');
        previewHeader.innerHTML = `<span>⏳</span> 正在加载：${escapeHtml(filePath)}`;
        previewContent.textContent = '读取内容中 ...';
        
        try {
            const response = await fetch(`/get_file_content?path=${encodeURIComponent(filePath)}`);
            if (response.ok) {
                const content = await response.text();
                previewHeader.innerHTML = `<span>✅</span> 文件预览 · ${escapeHtml(filePath)}`;
                previewContent.textContent = content;
                if (placeholder) placeholder.style.display = 'none';
            } else {
                previewHeader.innerHTML = `<span>🚫</span> 预览受限 · ${escapeHtml(filePath)}`;
                previewContent.textContent = `# 无法获取文件内容\n\n后端接口 /get_file_content 未实现或返回错误。\n\n如果需要完整预览功能，请后端实现该接口。\n\n文件名: ${filePath}\n状态码: ${response.status}`;
                if (placeholder) placeholder.style.display = 'none';
            }
        } catch (error) {
            previewHeader.innerHTML = `<span>⚠️</span> 网络错误`;
            previewContent.textContent = `# 文件预览不可用\n\n网络请求失败，可能原因：\n- 后端未配置 /get_file_content 路由\n- CORS 策略限制\n- 服务连接异常\n\n建议联系管理员启用预览功能。\n\n文件: ${filePath}`;
            if (placeholder) placeholder.style.display = 'none';
        }
    }
    
    function hideFilePreview() {
        const previewArea = document.getElementById('file-preview');
        const placeholder = document.getElementById('preview-placeholder');
        previewArea.classList.remove('show');
        if (placeholder) {
            placeholder.style.display = 'flex';
            placeholder.innerHTML = `<span style="font-size:2rem;">📄</span><span>点击左侧文件，可预览 YAML / TXT / MD 内容</span>`;
        }
    }
    
    function escapeHtml(str) {
        if (!str) return '';
        return str.replace(/[&<>]/g, function(m) {
            if (m === '&') return '&amp;';
            if (m === '<') return '&lt;';
            if (m === '>') return '&gt;';
            return m;
        });
    }
    
    function toggleFolder(li) {
        li.classList.toggle('expanded');
    }
    
    // 渲染树形 (完全基于本地字符，无外部字体)
    function renderTree(tree, parentElement, basePath = '') {
        const ul = document.createElement('ul');
        ul.classList.add('tree');
        tree.forEach(item => {
            const li = document.createElement('li');
            li.classList.add(item.type);
            const fullPath = basePath ? `${basePath}/${item.name}` : item.name;
            const textSpan = document.createTextNode(item.name);
            li.appendChild(textSpan);
            li.setAttribute('data-path', fullPath);
            
            li.addEventListener('click', (event) => {
                event.stopPropagation();
                if (item.type === 'file') {
                    selectFile(fullPath);
                } else if (item.type === 'directory') {
                    toggleFolder(li);
                }
            });
            
            if (item.children && item.children.length) {
                renderTree(item.children, li, fullPath);
            }
            ul.appendChild(li);
        });
        parentElement.appendChild(ul);
    }
    
    // 初始化加载目录树
    window.onload = async () => {
        const fileListContainer = document.getElementById('file-list');
        fileListContainer.innerHTML = '<div class="text-center py-10 text-slate-400"><span>⏳</span> 读取配置目录树...</div>';
        try {
            const response = await fetch('/get_config_tree');
            if (!response.ok) throw new Error('网络错误');
            const tree = await response.json();
            fileListContainer.innerHTML = '';
            renderTree(tree, fileListContainer);
        } catch (err) {
            fileListContainer.innerHTML = `<div class="text-center py-10 text-red-400"><span>⚠️</span> 无法加载目录树，请确保后端 /get_config_tree 可用<br><span class="text-xs">${escapeHtml(err.message)}</span></div>`;
        }
        
        // 表单提交加载效果
        const form = document.querySelector('form');
        const submitBtn = document.getElementById('submitBtn');
        const loadingMsgDiv = document.getElementById('loadingMsg');
        
        if (form) {
            form.addEventListener('submit', (event) => {
                if (submitBtn.disabled) {
                    event.preventDefault();
                    return;
                }
                submitBtn.disabled = true;
                submitBtn.innerHTML = '<span class="loading-spinner" style="border-top-color:white; border-color:rgba(255,255,255,0.3); margin-right:0.4rem;"></span> 执行中 ...';
                loadingMsgDiv.classList.add('show');
            });
        }
        
        hideFilePreview();
    };
