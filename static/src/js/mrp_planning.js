odoo.define('mrp.schedule.planningTree', function (require) {
    "use strict";

    var core = require('web.core');
    var ListController = require('web.ListController');
    var ListView = require('web.ListView');
    var ListRenderer = require('web.ListRenderer');
    var viewRegistry = require('web.view_registry');
    var SearchPanel = require('web.SearchPanel');
    var qweb = core.qweb;

    var ScheduleListController = ListController.extend({
        _onOpenRecord: function () {
            // Do nothing, which prevents the form view from opening
            return;
        }
    });

    var ScheduleSearchPanel = SearchPanel.extend({
        
        $miniCalender: undefined,

        miniCalendarActiveDate: moment().format('YYYY-MM-DD'),

        start: function() {
            this._initCalendar();
            return this._super();
        },

        getCategoryCounts: function(category) {
            let self = this;
            let domain = [['scheduled_date', '=', this.miniCalendarActiveDate]];
            if(this.searchDomain.length) domain.push(...this.searchDomain)
            this._rpc({
                model: this.model,
                method: 'web_read_group',
                fields: this.fields,
                domain: domain,
                groupBy: category.fieldName,
                lazy: true,
            })
            .then(function (result) {
                self.$el.find('.o_search_panel_field[data-field-name="' + category.fieldName + '"] .o_search_panel_category_value').each(function(){
                    let stage = $(this).data('id');
                    const group = result.groups.find(d => d.scheduled_stage === stage);
                    const count = group ? group.quantity : 0;

                    $(this).find('.o_search_panel_label_count').text(count);
                })
            });
        },

        on_attach_callback: function () {
            this.attachCalendar();
            this._super();
        },

        _render: function () {
            var self = this;
            this.$el.find('.o_search_panel_section').remove()
    
            // sort categories and filters according to their index
            var categories = Object.keys(this.categories).map(function (categoryId) {
                return self.categories[categoryId];
            });
            var filters = Object.keys(this.filters).map(function (filterId) {
                return self.filters[filterId];
            });
            var sections = categories.concat(filters).sort(function (s1, s2) {
                return s1.index - s2.index;
            });
    
            sections.forEach(function (section) {
                if (Object.keys(section.values).length) {
                    if (section.type === 'category') {
                        self.$el.append(self._renderCategory(section));
                    } else {
                        self.$el.append(self._renderFilter(section));
                    }
                }
            });
        },

        attachCalendar: function(){
            if(!this.$miniCalender) return;

            if(this.$el.find('.o_calendar_sidebar_container').length) return;
            
            this.$el.css({
                flex: '0 0 250px'
            });
          

            let $calenderContainer = $('<section class="o_calendar_sidebar_container o_search_panel_category mrp_calendar"><header class="o_search_panel_section_header text-uppercase"> <i class="mr-1 fa fa-calendar o_search_panel_section_icon" style=""></i> <b>Calender</b> </header> </section>');
            $calenderContainer.append(this.$miniCalender);

            this.$el.prepend($calenderContainer);
            $calenderContainer.after('<hr>');
        },

        getDomain: function () {
            let domain = this._super()
            domain.push(['scheduled_date', '=', this.miniCalendarActiveDate])
            return domain;
        },

        _getCategoryDefaultValue: function (category, validValues) {
            
            var storageKey = this._getLocalStorageKey(category);
            var value = this.call('local_storage', 'getItem', storageKey);

            if (!_.contains(validValues, value)) {
                return this.defaultValues[category.fieldName];
            }
            return value;
        },

        _renderCategory: function (category) {
            this.getCategoryCounts(category);
            return qweb.render('Schedule.SearchPanel.Category', {category: category});
        },

        _initCalendar: function() {
            var self = this;
            this.$miniCalender = $('<div class="o_calendar_mini"></div>');
            this.$miniCalender.datepicker({
                'onSelect': function (datum, obj) {
                    let selectedDate = moment(new Date(+obj.currentYear , +obj.currentMonth, +obj.currentDay));
                    self.miniCalendarActiveDate = selectedDate.format('YYYY-MM-DD');
                    self._notifyDomainUpdated();
                },
                'showOtherMonths': true,
                'dayNamesMin' : moment.weekdaysShort(),
                'monthNames': moment.monthsShort(),
                'beforeShowDay': function(date) {
                    // Check if it's Sunday (0 is Sunday in JavaScript)
                    if (date.getDay() === 0) {
                        return [false, 'disabled-sunday', 'Sundays are disabled'];
                    }
                    return [true, ''];
                }
            });
        },
    });

    var ScheduleListView = ListView.extend({
        config: _.extend({}, ListView.prototype.config, {
            Controller: ScheduleListController,
            SearchPanel: ScheduleSearchPanel
        }),
    });

    viewRegistry.add('planning_tree', ScheduleListView);

    var FGReportRenderer = ListRenderer.extend({
        _renderBody: function () {
            var self = this;
            var $rows = this._renderRows();
            return $('<tbody>').append($rows);
        },
    })

    var FGReportView = ListView.extend({
        config: _.extend({}, ListView.prototype.config, {
            Renderer: FGReportRenderer,
        }),
        init: function (viewInfo, params) {
            var self = this;
            params.hasSelectors = false;
            this._super.apply(this, arguments);
        }
    });

    viewRegistry.add('fg_report_tree', FGReportView);
});