/** @odoo-module **/
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { parseFloatTime } from "@web/views/fields/parsers";
import { useInputField } from "@web/views/fields/input_field_hook";
import { standardFieldProps } from "@web/views/fields/standard_field_props";
import {
    Component,
    onMounted,
    onWillDestroy,
    onWillStart,
    proxy,
    signal,
    useProps,
} from "@odoo/owl";

// Format a duration in minutes as H:MM:SS
function formatMinutes(value) {
    if (value === false) {
        return "";
    }
    const isNegative = value < 0;
    if (isNegative) {
        value = Math.abs(value);
    }
    const hours = Math.floor(value / 60);
    const minutes = `${Math.floor(value % 60)}`.padStart(2, "0");
    const seconds = `${Math.floor((value % 1) * 60)}`.padStart(2, "0");
    return `${isNegative ? "-" : ""}${hours}:${minutes}:${seconds}`;
}

export class TaskTimer extends Component {
    static template = "project_task_timer.TaskTimer";
    props = useProps(standardFieldProps);

    inputRef = signal.ref();
    toggleRef = signal.ref();

    setup() {
        this.orm = useService("orm");
        this.timerRunning = false;
        this.state = proxy({
            duration: this.props.record.data[this.props.name] || 0,
        });
        useInputField({
            getValue: () => this.durationFormatted,
            ref: this.inputRef,
            parse: (v) => parseFloatTime(v),
        });
        onWillStart(async () => {
            // Add the time of the timesheet line that is still running
            const { record } = this.props;
            if (!record.model.useSampleModel && record.data.task_timer) {
                const additional = await this.orm.call(
                    "project.task", "get_working_duration", [record.resId]
                );
                this.state.duration += additional;
            }
        });
        onMounted(() => {
            if (this.props.record.data.task_timer) {
                const toggle = this.toggleRef();
                if (toggle) {
                    toggle.checked = true;
                }
                this._runTimer();
                this.timerRunning = true;
            }
        });
        onWillDestroy(() => clearTimeout(this.timer));
    }

    get durationFormatted() {
        return formatMinutes(this.state.duration);
    }

    async toggleFunction() {
        const resId = this.props.record.resId;
        if (this.timerRunning) {
            clearTimeout(this.timer);
            this.timerRunning = false;
            await this.orm.call("project.task", "action_toggle_start", [resId, false]);
            window.location.reload();
        } else {
            this._runTimer();
            this.timerRunning = true;
            await this.orm.call("project.task", "action_toggle_start", [resId, true]);
        }
    }

    _runTimer() {
        this.timer = setTimeout(() => {
            this.state.duration += 1 / 60;
            this._runTimer();
        }, 1000);
    }
}

export const taskTimer = {
    component: TaskTimer,
    supportedTypes: ["float"],
};

registry.category("fields").add("task_timer", taskTimer);
registry.category("formatters").add("task_timer", formatMinutes);
