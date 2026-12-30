<template>
    <!-- 1. Workflow Configuration (Merged) -->
    <Collapse v-model="isWorkflowConfigOpen">
        <template #header>
            <strong>
                <Heroicon name="Cog6ToothIcon" class="w-5 h-5 inline-block mr-2" />
                <span>{{ t('workflowConfigTitle') }}</span>
            </strong>
        </template>

        <!-- Top: Configure default workflow button -->
        <div class="mb-3">
            <Button variant="outline-primary" @click="openDefaultWorkflowModal">
                <Heroicon name="Cog6ToothIcon" class="w-4 h-4 mr-2" />
                {{ t('openExtWorkflowBtn') }}
            </Button>
        </div>
        <!-- Workflow type selection -->
        <div class="mb-3">
            <select class="w-full px-3 py-1.5 text-sm border border-gray-300 dark:border-gray-600 rounded bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 focus:outline-none focus:ring-2 focus:ring-primary"
                    v-model="form.workflow_type"
                    @change="saveSetting('translator_last_workflow', form.workflow_type)">
                <option value="markdown_based">{{ t('workflowOptionMarkdown') }}</option>
                <option value="docx">{{ t('workflowOptionDocx') }}</option>
                <option value="xlsx">{{ t('workflowOptionXlsx') }}</option>
                <option value="epub">{{ t('workflowOptionEpub') }}</option>
                <option value="txt">{{ t('workflowOptionTxt') }}</option>
                <option value="pptx">{{ t('workflowOptionPptx') }}</option>
                <option value="srt">{{ t('workflowOptionSrt') }}</option>
                <option value="ass">{{ t('workflowOptionAss') }}</option>
                <option value="json">{{ t('workflowOptionJson') }}</option>
                <option value="html">{{ t('workflowOptionHtml') }}</option>
            </select>
        </div>
        <hr class="border-gray-200 dark:border-gray-700 my-4">
        <!-- Workflow-specific options -->
        <template v-if="currentWorkflowConfig">
            <!-- Common Insert Mode -->
            <div class="mb-3" v-if="currentWorkflowConfig.hasInsertMode">
                <label class="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">{{ t('insertModeLabel') }}</label>
                <select class="w-full px-3 py-1.5 text-sm border border-gray-300 dark:border-gray-600 rounded bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 focus:outline-none focus:ring-2 focus:ring-primary"
                        v-model="workflowParams[form.workflow_type].insert_mode"
                        @change="saveWorkflowParam('insert_mode')">
                    <option value="replace">{{ t('insertModeReplace') }}</option>
                    <option value="append">{{ t('insertModeAppend') }}</option>
                    <option value="prepend">{{ t('insertModePrepend') }}</option>
                </select>
                <div class="text-sm text-gray-500 dark:text-gray-400 mt-1">
                    {{ t(currentWorkflowConfig.insertHelpKey || 'insertModeHelpTxt') }}
                </div>
            </div>
            <!-- Common Separator -->
            <div class="mb-3" v-if="currentWorkflowConfig.hasInsertMode"
                 v-show="['append', 'prepend'].includes(workflowParams[form.workflow_type].insert_mode)">
                <label class="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">{{ t('separatorLabel') }}</label>
                <input type="text"
                       class="w-full px-3 py-1.5 text-sm border border-gray-300 dark:border-gray-600 rounded bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 focus:outline-none focus:ring-2 focus:ring-primary"
                       v-model="workflowParams[form.workflow_type].separator"
                       @input="saveWorkflowParam('separator')"
                       :placeholder="t(currentWorkflowConfig.separatorPlaceholderKey || 'separatorPlaceholderSimple')">
                <div class="text-sm text-gray-500 dark:text-gray-400 mt-1"
                     v-html="t(currentWorkflowConfig.separatorHelpKey || 'separatorHelp')"></div>
            </div>

            <!-- DOCX Password -->
            <div class="mb-3" v-if="form.workflow_type === 'docx'">
                <label class="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">{{ t('docxPasswordLabel') }}</label>
                <div class="flex">
                    <input :type="showDocxPassword ? 'text' : 'password'"
                           autocomplete="new-password"
                           class="flex-1 px-3 py-1.5 text-sm border border-gray-300 dark:border-gray-600 rounded-l bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 focus:outline-none focus:ring-2 focus:ring-primary"
                           v-model="workflowParams.docx.office_password"
                           @input="saveWorkflowParam('office_password')"
                           :placeholder="t('passwordPlaceholder')">
                    <button class="px-3 py-1.5 text-sm border border-l-0 border-gray-300 dark:border-gray-600 rounded-r bg-gray-50 dark:bg-gray-600 text-gray-700 dark:text-gray-300 hover:bg-gray-100 dark:hover:bg-gray-500 transition-colors"
                            type="button"
                            @click="showDocxPassword = !showDocxPassword">
                        <Heroicon v-if="showDocxPassword" name="EyeSlashIcon" class="w-5 h-5" />
                        <Heroicon v-else name="EyeIcon" class="w-5 h-5" />
                    </button>
                </div>
                <div class="text-sm text-gray-500 dark:text-gray-400 mt-1">{{ t('passwordHelp') }}</div>
            </div>

            <!-- TXT Specific -->
            <div class="mb-3" v-if="form.workflow_type === 'txt'">
                <label class="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">{{ t('segmentModeLabel') }}</label>
                <select class="w-full px-3 py-1.5 text-sm border border-gray-300 dark:border-gray-600 rounded bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 focus:outline-none focus:ring-2 focus:ring-primary"
                        v-model="workflowParams.txt.segment_mode"
                        @change="saveWorkflowParam('segment_mode')">
                    <option value="line">{{ t('segmentModeLine') }}</option>
                    <option value="paragraph">{{ t('segmentModeParagraph') }}</option>
                    <option value="none">{{ t('segmentModeNone') }}</option>
                </select>
                <div class="text-sm text-gray-500 dark:text-gray-400 mt-1">{{ t('segmentModeHelp') }}</div>
            </div>
            <!-- XLSX Specific -->
            <div class="mb-3" v-if="form.workflow_type === 'xlsx'">
                <label class="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">{{ t('xlsxTranslateRegionsLabel') }}</label>
                <textarea class="w-full px-3 py-1.5 text-sm border border-gray-300 dark:border-gray-600 rounded bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 focus:outline-none focus:ring-2 focus:ring-primary"
                          v-model="workflowParams.xlsx.translate_regions"
                          @input="saveWorkflowParam('translate_regions')" rows="3"
                          :placeholder="t('xlsxTranslateRegionsPlaceholder')"></textarea>
            </div>
            <!-- XLSX Password -->
            <div class="mb-3" v-if="form.workflow_type === 'xlsx'">
                <label class="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">{{ t('xlsxPasswordLabel') }}</label>
                <div class="flex">
                    <input :type="showXlsxPassword ? 'text' : 'password'"
                           autocomplete="new-password"
                           class="flex-1 px-3 py-1.5 text-sm border border-gray-300 dark:border-gray-600 rounded-l bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 focus:outline-none focus:ring-2 focus:ring-primary"
                           v-model="workflowParams.xlsx.office_password"
                           @input="saveWorkflowParam('office_password')"
                           :placeholder="t('passwordPlaceholder')">
                    <button class="px-3 py-1.5 text-sm border border-l-0 border-gray-300 dark:border-gray-600 rounded-r bg-gray-50 dark:bg-gray-600 text-gray-700 dark:text-gray-300 hover:bg-gray-100 dark:hover:bg-gray-500 transition-colors"
                            type="button"
                            @click="showXlsxPassword = !showXlsxPassword">
                        <Heroicon v-if="showXlsxPassword" name="EyeSlashIcon" class="w-5 h-5" />
                        <Heroicon v-else name="EyeIcon" class="w-5 h-5" />
                    </button>
                </div>
                <div class="text-sm text-gray-500 dark:text-gray-400 mt-1">{{ t('passwordHelp') }}</div>
            </div>
            <!-- JSON Specific -->
            <div class="mb-3" v-if="form.workflow_type === 'json'">
                <label class="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">{{ t('jsonPathLabel') }}</label>
                <textarea class="w-full px-3 py-1.5 text-sm border border-gray-300 dark:border-gray-600 rounded bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 focus:outline-none focus:ring-2 focus:ring-primary"
                          :class="{'border-red-500 dark:border-red-400': errors.json_paths}"
                          v-model="workflowParams.json.json_paths"
                          @input="saveWorkflowParam('json_paths'); clearError('json_paths')"
                          rows="4" required
                          :placeholder="t('jsonPathPlaceholder')"></textarea>
                <div class="text-sm text-gray-500 dark:text-gray-400 mt-1" v-html="t('jsonPathHelp')"></div>
            </div>
        </template>
        <!-- Markdown Parsing Settings (only shown for markdown_based workflow) -->
        <div v-if="form.workflow_type === 'markdown_based'">
            <div class="mb-3">
                <label class="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">{{ t('parsingEngineLabel') }}</label>
                <select class="w-full px-3 py-1.5 text-sm border border-gray-300 dark:border-gray-600 rounded bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 focus:outline-none focus:ring-2 focus:ring-primary"
                        v-model="form.convert_engine"
                        @change="saveSetting('translator_convert_engin', form.convert_engine)">
                    <option value="identity" v-if="showIdentityOption">
                        {{ t('engineOptionIdentity') || '已经是markdown' }}
                    </option>
                    <option v-for="eng in enginList" :key="eng" :value="eng">
                        {{ t('engineOption' + capitalize(eng)) || eng }}
                    </option>
                </select>
                <div class="text-sm text-gray-500 dark:text-gray-400 mt-1">{{ t('parsingEngineHelp') }}</div>
            </div>

            <div v-if="form.convert_engine === 'ollama_ocr'" class="mb-3 text-sm">
                <p class="mb-2 text-gray-500 dark:text-gray-400">{{ t('ollamaOcrHelp') }}</p>
                <label v-for="key in ['ollama_ocr_base_url', 'ollama_ocr_model']" :key="key" class="block mb-2">
                    {{ t(key) }}
                    <input type="text" v-model="form[key]" required
                           class="block w-full border rounded px-3 py-1.5 mt-1 dark:bg-gray-700 dark:border-gray-600"
                           :class="{ 'border-red-500 dark:border-red-400': errors[key] }"
                           @change="saveSetting(key, form[key]); clearError(key)">
                </label>
                <label class="block">
                    {{ t('ollama_ocr_prompt') }}
                    <textarea v-model="form.ollama_ocr_prompt" rows="2" required
                              class="block w-full border rounded px-3 py-1.5 mt-1 dark:bg-gray-700 dark:border-gray-600"
                              :class="{ 'border-red-500 dark:border-red-400': errors.ollama_ocr_prompt }"
                              @change="saveSetting('ollama_ocr_prompt', form.ollama_ocr_prompt); clearError('ollama_ocr_prompt')"></textarea>
                </label>
            </div>

            <!-- Mineru Cloud Config -->
            <div v-if="form.convert_engine === 'mineru'">
                <div class="mb-3">
                    <label class="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
                        Mineru Token
                        <a href="https://mineru.net/apiManage/token" target="_blank" class="ml-1 text-primary hover:underline">
                            <Heroicon name="ArrowTopRightOnSquareIcon" class="w-4 h-4 inline" />
                        </a>
                    </label>
                    <div class="flex">
                        <input :type="showMineruToken ? 'text' : 'password'"
                               autocomplete="new-password"
                               class="flex-1 px-3 py-1.5 text-sm border border-gray-300 dark:border-gray-600 rounded-l bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 focus:outline-none focus:ring-2 focus:ring-primary"
                               :class="{'border-red-500 dark:border-red-400': errors.mineru_token}"
                               v-model="form.mineru_token"
                               @change="saveSetting('translator_mineru_token', form.mineru_token); clearError('mineru_token')"
                               :placeholder="t('mineruTokenPlaceholder')">
                        <button class="px-3 py-1.5 text-sm border border-l-0 border-gray-300 dark:border-gray-600 rounded-r bg-gray-50 dark:bg-gray-600 text-gray-700 dark:text-gray-300 hover:bg-gray-100 dark:hover:bg-gray-500 transition-colors"
                                type="button"
                                @click="emit('update:showMineruToken', !showMineruToken)">
                            <Heroicon v-if="showMineruToken" name="EyeSlashIcon" class="w-5 h-5" />
                            <Heroicon v-else name="EyeIcon" class="w-5 h-5" />
                        </button>
                    </div>
                </div>
                <div class="mb-3">
                    <label class="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">{{ t('modelVersionLabel') }}</label>
                    <select class="w-full px-3 py-1.5 text-sm border border-gray-300 dark:border-gray-600 rounded bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 focus:outline-none focus:ring-2 focus:ring-primary"
                            v-model="form.model_version"
                            @change="saveSetting('translator_model_version', form.model_version)">
                        <option value="vlm">{{ t('modelVersionVlm') }}</option>
                        <option value="MinerU-HTML">MinerU-HTML</option>
                        <option value="pipeline">{{ t('modelVersionPipline') }}</option>
                    </select>
                    <div class="text-sm text-gray-500 dark:text-gray-400 mt-1">{{ t('modelVersionHelp') }}</div>
                </div>
                <div class="mb-3">
                    <label class="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">{{ t('mineruLanguageLabel') }}</label>
                    <select class="w-full px-3 py-1.5 text-sm border border-gray-300 dark:border-gray-600 rounded bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 focus:outline-none focus:ring-2 focus:ring-primary"
                            v-model="form.mineru_language"
                            @change="saveSetting('translator_mineru_language', form.mineru_language)">
                        <option v-for="lang in mineruLangOptions" :key="lang.val" :value="lang.val">
                            {{ lang.label }}
                        </option>
                    </select>
                </div>
            </div>

            <!-- Mineru Local Deploy Config -->
            <div v-if="form.convert_engine === 'mineru_deploy'"
                 class="border border-gray-300 dark:border-gray-600 p-3 rounded mb-3">
                <div class="mb-3">
                    <label class="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">{{ t('mineruDeployBaseUrlLabel') }}</label>
                    <input type="url"
                           class="w-full px-3 py-1.5 text-sm border border-gray-300 dark:border-gray-600 rounded bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 focus:outline-none focus:ring-2 focus:ring-primary"
                           :class="{'border-red-500 dark:border-red-400': errors.mineru_deploy_base_url}"
                           v-model="form.mineru_deploy_base_url"
                           @change="saveSetting('mineru_deploy_base_url', form.mineru_deploy_base_url); clearError('mineru_deploy_base_url')"
                           required :placeholder="t('mineruDeployBaseUrlPlaceholder')">
                </div>
                <div class="mb-3">
                    <label for="mineru-deploy-api-key" class="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">{{ t('mineruDeployApiKeyLabel') }}</label>
                    <div class="flex">
                        <input id="mineru-deploy-api-key"
                               :type="showMineruDeployApiKey ? 'text' : 'password'"
                               autocomplete="new-password"
                               class="flex-1 min-w-0 px-3 py-1.5 text-sm border border-gray-300 dark:border-gray-600 rounded-l bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 focus:outline-none focus:ring-2 focus:ring-primary"
                               v-model="form.mineru_deploy_api_key"
                               @change="saveSetting('mineru_deploy_api_key', form.mineru_deploy_api_key)"
                               :placeholder="t('mineruDeployApiKeyPlaceholder')">
                        <button type="button"
                                class="px-3 py-1.5 border border-l-0 border-gray-300 dark:border-gray-600 rounded-r text-gray-700 dark:text-gray-300"
                                :aria-label="t(showMineruDeployApiKey ? 'mineruDeployApiKeyHide' : 'mineruDeployApiKeyShow')"
                                :aria-pressed="showMineruDeployApiKey"
                                @click="showMineruDeployApiKey = !showMineruDeployApiKey">
                            <Heroicon :name="showMineruDeployApiKey ? 'EyeSlashIcon' : 'EyeIcon'" class="w-4 h-4" />
                        </button>
                    </div>
                    <div class="text-sm text-gray-500 dark:text-gray-400 mt-1">{{ t('mineruDeployApiKeyHelp') }}</div>
                </div>
                <div class="mb-3">
                    <label class="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">{{ t('mineruDeployBackendLabel') }}</label>
                    <select class="w-full px-3 py-1.5 text-sm border border-gray-300 dark:border-gray-600 rounded bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 focus:outline-none focus:ring-2 focus:ring-primary"
                            v-model="form.mineru_deploy_backend"
                            @change="saveSetting('mineru_deploy_backend', form.mineru_deploy_backend)">
                        <option value="flash">flash (4.x)</option>
                        <option value="basic">basic (4.x)</option>
                        <option value="standard">standard (4.x)</option>
                        <option value="advanced">advanced (4.x)</option>
                        <option value="pipeline">pipeline</option>
                        <option value="vlm-engine">vlm-engine</option>
                        <option value="vlm-http-client">vlm-http-client</option>
                        <option value="hybrid-engine">hybrid-engine</option>
                        <option value="hybrid-http-client">hybrid-http-client</option>
                    </select>
                </div>

                <div class="mb-3" v-if="form.mineru_deploy_backend.startsWith('hybrid-')">
                    <div class="flex items-center mb-1">
                        <label class="text-sm font-medium text-gray-700 dark:text-gray-300">{{ t('mineruDeployEffortLabel') }}</label>
                        <Tooltip :content="t('mineruDeployEffortTooltip')">
                            <Heroicon name="QuestionMarkCircleIcon" class="w-4 h-4 ml-2 text-gray-400 cursor-help" />
                        </Tooltip>
                    </div>
                    <select class="w-full px-3 py-1.5 text-sm border border-gray-300 dark:border-gray-600 rounded bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 focus:outline-none focus:ring-2 focus:ring-primary"
                            v-model="form.mineru_deploy_effort"
                            @change="saveSetting('mineru_deploy_effort', form.mineru_deploy_effort)">
                        <option value="medium">medium</option>
                        <option value="high">high</option>
                    </select>
                </div>

                <div class="mb-3">
                    <label class="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">{{ t('mineruDeployParseMethodLabel') }}</label>
                    <select class="w-full px-3 py-1.5 text-sm border border-gray-300 dark:border-gray-600 rounded bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 focus:outline-none focus:ring-2 focus:ring-primary"
                            v-model="form.mineru_deploy_parse_method"
                            @change="saveSetting('mineru_deploy_parse_method', form.mineru_deploy_parse_method)">
                        <option value="auto">auto</option>
                        <option value="txt">txt</option>
                        <option value="ocr">ocr</option>
                    </select>
                </div>

                <!-- Condition: If Backend is Pipeline or Hybrid, show Lang List -->
                <div class="mb-3"
                     v-if="['pipeline', 'hybrid-engine', 'hybrid-http-client'].includes(form.mineru_deploy_backend)">
                    <label class="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">{{ t('mineruDeployLangListLabel') }}</label>
                    <div class="grid grid-cols-2 sm:grid-cols-3 gap-2">
                        <label v-for="lang in mineruLangOptions" :key="lang.val"
                               class="inline-flex items-center gap-2 cursor-pointer">
                            <input type="checkbox"
                                   :value="lang.val"
                                   v-model="form.mineru_deploy_lang_list"
                                   @change="saveSettingArray('mineru_deploy_lang_list', form.mineru_deploy_lang_list)"
                                   class="w-4 h-4 rounded border-gray-300 text-primary focus:ring-primary dark:border-gray-600 dark:bg-gray-700">
                            <span class="text-sm text-gray-700 dark:text-gray-300">{{ lang.label }}</span>
                        </label>
                    </div>
                </div>

                <!-- Condition: If Backend is vlm-http-client or hybrid-http-client, show Server URL -->
                <div class="mb-3"
                     v-if="['vlm-http-client', 'hybrid-http-client'].includes(form.mineru_deploy_backend)">
                    <label class="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">{{ t('mineruDeployServerUrlLabel') }}</label>
                    <input type="url"
                           class="w-full px-3 py-1.5 text-sm border border-gray-300 dark:border-gray-600 rounded bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 focus:outline-none focus:ring-2 focus:ring-primary"
                           v-model="form.mineru_deploy_server_url"
                           @change="saveSetting('mineru_deploy_server_url', form.mineru_deploy_server_url)"
                           :placeholder="t('mineruDeployServerUrlPlaceholder')">
                </div>

                <div class="grid grid-cols-2 gap-3">
                    <div class="mb-3">
                        <label class="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">{{ t('mineruDeployStartPageLabel') }}</label>
                        <input type="number"
                               class="w-full px-3 py-1.5 text-sm border border-gray-300 dark:border-gray-600 rounded bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 focus:outline-none focus:ring-2 focus:ring-primary"
                               v-model="form.mineru_deploy_start_page"
                               @change="saveSetting('mineru_deploy_start_page', form.mineru_deploy_start_page)"
                               min="0">
                    </div>
                    <div class="mb-3">
                        <label class="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">{{ t('mineruDeployEndPageLabel') }}</label>
                        <input type="number"
                               class="w-full px-3 py-1.5 text-sm border border-gray-300 dark:border-gray-600 rounded bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 focus:outline-none focus:ring-2 focus:ring-primary"
                               v-model="form.mineru_deploy_end_page"
                               @change="saveSetting('mineru_deploy_end_page', form.mineru_deploy_end_page)"
                               min="0">
                    </div>
                </div>
                <Toggle v-model="form.mineru_deploy_formula_enable"
                        :label="t('mineruDeployFormulaEnableLabel')"
                        @update:modelValue="saveSetting('mineru_deploy_formula_enable', form.mineru_deploy_formula_enable)"
                        class="mb-2" />
                <Toggle v-model="form.mineru_deploy_table_enable"
                        :label="t('mineruDeployTableEnableLabel')"
                        @update:modelValue="saveSetting('mineru_deploy_table_enable', form.mineru_deploy_table_enable)"
                        class="mb-2" />
                <div class="flex items-center mb-2">
                    <Toggle v-model="form.mineru_deploy_image_analysis"
                            :label="t('mineruDeployImageAnalysisLabel')"
                            @update:modelValue="saveSetting('mineru_deploy_image_analysis', form.mineru_deploy_image_analysis)" />
                    <Tooltip :content="t('mineruDeployImageAnalysisTooltip')">
                        <Heroicon name="QuestionMarkCircleIcon" class="w-4 h-4 ml-2 text-gray-400 cursor-help" />
                    </Tooltip>
                </div>
            </div>


            <div class="mt-3">
                <Toggle v-if="ocrOptions.showFormula"
                        v-model="form.formula_ocr"
                        :label="t('formulaOcrLabel')"
                        @update:modelValue="saveSetting('translator_formula_ocr', form.formula_ocr)"
                        class="mb-2" />
            </div>

            <!-- Markdown to Docx Engine Selector -->
            <div class="border-t border-gray-200 dark:border-gray-700 mt-3 pt-3">
                <label class="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">{{ t('md2docxEngineLabel') || 'Markdown转Docx引擎' }}</label>
                <select class="w-full px-3 py-1.5 text-sm border border-gray-300 dark:border-gray-600 rounded bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 focus:outline-none focus:ring-2 focus:ring-primary"
                        v-model="form.md2docx_engine"
                        @change="saveSetting('translator_md2docx_engine', form.md2docx_engine)">
                    <option :value="null">{{ t('engineOptionNone') || '不生成docx' }}</option>
                    <option value="auto">{{ t('engineOptionAuto') || '自动选择' }}</option>
                    <option value="python">{{ t('engineOptionPython') || '纯Python' }}</option>
                    <option value="pandoc">{{ t('engineOptionPandoc') || 'Pandoc' }}</option>
                </select>
                <div class="text-sm text-gray-500 dark:text-gray-400 mt-1">{{ t('md2docxEngineHelp') || '选择将Markdown导出为Docx的方式' }}</div>
            </div>
        </div>
    </Collapse>
</template>

<script setup>
import { computed, inject, ref } from 'vue';
import { mineruLangOptions } from '../../constants/mineruLanguages';
import { capitalize } from '../../utils/helpers';
import Collapse from '../ui/Collapse.vue';
import Button from '../ui/Button.vue';
import Toggle from '../ui/Toggle.vue';
import Tooltip from '../ui/Tooltip.vue';
import Heroicon from '../ui/Heroicon.vue';

const props = defineProps({
    t: Function,
    enginList: Array,
    showMineruToken: Boolean,
    showIdentityOption: Boolean,
});

const emit = defineEmits([
    'update:showMineruToken',
    'openDefaultWorkflowModal',
]);

// Inject from parent
const form = inject('form');
const workflowParams = inject('workflowParams');
const errors = inject('errors');
const saveSetting = inject('saveSetting');
const saveSettingArray = inject('saveSettingArray');
const saveWorkflowParam = inject('saveWorkflowParam');
const clearError = inject('clearError');

// Local state for collapse
const isWorkflowConfigOpen = ref(false);
const showDocxPassword = ref(false);
const showXlsxPassword = ref(false);
const showMineruDeployApiKey = ref(false);

const openDefaultWorkflowModal = () => {
    emit('openDefaultWorkflowModal');
};

const currentWorkflowConfig = computed(() => {
    const map = {
        'txt': {
            titleKey: 'txtSettingsTitleText',
            icon: 'bi-filetype-txt',
            hasInsertMode: true,
            insertHelpKey: 'insertModeHelpTxt'
        },
        'docx': {
            titleKey: 'docxSettingsTitleText',
            icon: 'bi-file-earmark-word',
            hasInsertMode: true,
            insertHelpKey: 'insertModeHelpDocx'
        },
        'xlsx': {
            titleKey: 'xlsxSettingsTitleText',
            icon: 'bi-file-earmark-spreadsheet',
            hasInsertMode: true,
            insertHelpKey: 'insertModeHelpXlsx'
        },
        'srt': {
            titleKey: 'srtSettingsTitleText',
            icon: 'bi-file-text',
            hasInsertMode: true,
            insertHelpKey: 'insertModeHelpSrt'
        },
        'epub': {
            titleKey: 'epubSettingsTitleText',
            icon: 'bi-book',
            hasInsertMode: true,
            insertHelpKey: 'insertModeHelpEpub'
        },
        'html': {
            titleKey: 'htmlSettingsTitleText',
            icon: 'bi-filetype-html',
            hasInsertMode: true,
            insertHelpKey: 'insertModeHelpHtml'
        },
        'ass': {
            titleKey: 'assSettingsTitleText',
            icon: 'bi-file-easel',
            hasInsertMode: true,
            insertHelpKey: 'insertModeHelpAss',
            separatorHelpKey: 'separatorHelpAss',
            separatorPlaceholderKey: 'separatorPlaceholderAss'
        },
        'pptx': {
            titleKey: 'pptxSettingsTitleText',
            icon: 'bi-file-slides',
            hasInsertMode: true,
            insertHelpKey: 'insertModeHelpPptx'
        },
        'json': {titleKey: 'jsonSettingsTitleText', icon: 'bi-signpost-split', hasInsertMode: false},
    };
    return map[form.workflow_type];
});

const ocrOptions = computed(() => ({
    showFormula: form.convert_engine === 'mineru',
}));
</script>
