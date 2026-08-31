#!/usr/bin/env node

const fs = require('fs');
const path = require('path');
const inquirer = require('inquirer');
const templates = require('./templates.json');

const AGENTFLOW_ROOT = '.agentflow';

function getNowISO() {
    return new Date().toISOString().replace(/\.\d{3}Z$/, 'Z');
}

function writeFiles(keys, targetDir = '.') {
    const rootPath = path.join(targetDir, AGENTFLOW_ROOT);
    const now = getNowISO();
    let count = 0;

    for (const key of keys) {
        if (!templates[key]) continue;
        
        const fullPath = path.join(rootPath, key);
        const dir = path.dirname(fullPath);
        
        if (!fs.existsSync(dir)) {
            fs.mkdirSync(dir, { recursive: true });
        }
        
        let content = templates[key];
        if (key !== 'sources.yaml' && key !== '.gitignore') {
            content = content.replace(/\{\{NOW\}\}/g, now);
        }
        
        fs.writeFileSync(fullPath, content, 'utf8');
        console.log(`  created .agentflow/${key}`);
        count++;
    }
    console.log(`\n✅ Done! ${count} files written to .agentflow/\n`);
    console.log(`🚀 NEXT STEPS:`);
    console.log(`1. Edit .agentflow/AGENT_CONTEXT.md to define your tech stack and rules.`);
    console.log(`2. Write your task inside a new file in .agentflow/prompts/`);
    console.log(`3. Prompt your AI Agent to read .agentflow/AGENTFLOW.md and start the task!`);
}

function getAllKeys() {
    return Object.keys(templates);
}

function getCoreKeys() {
    return getAllKeys().filter(k => !k.startsWith('skills/'));
}

function getKeysForSkills(skillNames) {
    const keys = [];
    for (const k of getAllKeys()) {
        if (k.startsWith('skills/')) {
            const skillName = k.split('/')[1];
            if (skillNames.includes(skillName)) {
                keys.push(k);
            }
        }
    }
    return keys;
}

const args = process.argv.slice(2);

async function run() {
    if (args.includes('--all')) {
        console.log('Scaffolding entire AgentFlow base...');
        writeFiles(getAllKeys());
        return;
    }

    const skillsArg = args.find(a => a.startsWith('--skills='));
    const filesArg = args.find(a => a.startsWith('--files='));

    if (skillsArg || filesArg) {
        let keys = getCoreKeys();
        
        if (skillsArg) {
            const requestedSkills = skillsArg.split('=')[1].split(',').map(s => s.trim());
            keys = keys.concat(getKeysForSkills(requestedSkills));
        }
        
        if (filesArg) {
            const requestedFiles = filesArg.split('=')[1].split(',').map(f => f.trim());
            if (!skillsArg) {
                keys = requestedFiles;
            } else {
                keys = keys.concat(requestedFiles);
            }
        }
        
        keys = [...new Set(keys)];
        console.log('Scaffolding requested configuration...');
        writeFiles(keys);
        return;
    }

    console.log('Welcome to AgentFlow Scaffold CLI\n');
    
    const { mode } = await inquirer.prompt([
        {
            type: 'list',
            name: 'mode',
            message: 'What would you like to scaffold?',
            choices: [
                { name: '1) Download entire AGENTFLOW base (Recommended)', value: 'all' },
                { name: '2) Choose specific skills to include', value: 'skills' },
                { name: '3) Choose specific files only', value: 'files' },
            ]
        }
    ]);

    if (mode === 'all') {
        writeFiles(getAllKeys());
    } 
    else if (mode === 'skills') {
        const availableSkills = [...new Set(
            getAllKeys()
                .filter(k => k.startsWith('skills/'))
                .map(k => k.split('/')[1])
        )];
        
        const { selectedSkills } = await inquirer.prompt([
            {
                type: 'checkbox',
                name: 'selectedSkills',
                message: 'Select the skills you want to include (Core files are included automatically):',
                choices: availableSkills.map(s => ({ name: s, value: s, checked: true }))
            }
        ]);
        
        let keys = getCoreKeys();
        keys = keys.concat(getKeysForSkills(selectedSkills));
        writeFiles(keys);
    } 
    else if (mode === 'files') {
        const { selectedFiles } = await inquirer.prompt([
            {
                type: 'checkbox',
                name: 'selectedFiles',
                message: 'Select the exact files you want to scaffold:',
                choices: getAllKeys().map(f => ({ name: f, value: f }))
            }
        ]);
        
        if (selectedFiles.length === 0) {
            console.log('No files selected. Exiting.');
            return;
        }
        writeFiles(selectedFiles);
    }
}

run().catch(err => {
    console.error(err);
    process.exit(1);
});
